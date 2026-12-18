# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
# pylint: disable=too-many-lines
"""Utilities for handling data."""

from __future__ import annotations

from copy import deepcopy
import datetime
import json
import os
from pathlib import Path
import re
import sys
from typing import TYPE_CHECKING, Any
from uuid import uuid4
import warnings

from dateutil.parser import parse
import numpy as np
from qcodes.instrument import (
    ChannelTuple,
    Instrument,
    InstrumentBase,
    InstrumentModule,
)
import xarray as xr

from quantify.data.constants import METADATA_FILENAME
import quantify.data.dataset_adapters as da
from quantify.data.types import TUID
from quantify.utilities.general import (
    delete_keys_from_dict,
    get_subclasses,
    load_json,
    load_json_safe,
)

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable

    from qcodes.parameters import ParameterBase

    from quantify.measurement.types import Gettable, Settable  # type: ignore


# this is a pointer to the module object instance itself.
this = sys.modules[__name__]
this._datadir = None  # type: ignore

# FIXME: This environment variable is needed to avoid locking when loading a dataset.
# Remove when dataset v2 gets implemented and merged!
os.environ["HDF5_USE_FILE_LOCKING"] = "FALSE"

DATASET_NAME = "dataset.hdf5"
QUANTITIES_OF_INTEREST_NAME = "quantities_of_interest.json"
PROCESSED_DATASET_NAME = "dataset_processed.hdf5"

# Name of the one sweep dimension that all setpoints and channels of a dataset v2
# share. It never has a coordinate of its own.
MC_POINT_DIM = "mc_point"

# Name of the attribute that marks a dataset v2. Unlike ``mc_point`` it stays when the
# dataset is reshaped, for example onto a grid.
DATASET_V2_ATTR = "dataset_v2"


# pylint: disable=keyword-arg-before-vararg
class DecodeToNumpy(json.JSONDecoder):
    """Decodes a JSON object to Python/Numpy objects."""

    def __init__(self, list_to_ndarray: bool = False, *args, **kwargs) -> None:
        """Decodes a JSON object to Python/Numpy objects.

        Example
        -------
        json.loads(json_string, cls=DecodeToNumpy, list_to_numpy=True)

        Parameters
        ----------
        list_to_ndarray
            If True, will try to convert python lists to a numpy array.
        args
            Additional args to be passed to :class:`json.JSONDecoder`.
        kwargs
            Additional kwargs to be passed to :class:`json.JSONDecoder`.

        """
        self.list_to_ndarray = list_to_ndarray
        json.JSONDecoder.__init__(self, object_hook=self._object_hook, *args, **kwargs)

    def _object_hook(self, obj: dict) -> dict:
        """Custom deserialization hook that converts lists to np.arrays."""
        for key, val in obj.items():
            if self.list_to_ndarray and isinstance(val, list):
                obj[key] = np.array(val)

        return obj


def default_datadir(verbose: bool = True) -> Path:
    """Returns (and optionally print) a default datadir path.

    Uses the :envvar:`QUANTIFY_DATADIR` environment variable if set,
    otherwise falls back to ``~/quantify-data``.

    Intended for fast prototyping, tutorials, examples, etc..

    Parameters
    ----------
    verbose
        If ``True`` prints the returned datadir.

    Returns
    -------
    Path
        The path to the data directory.

    """
    env_datadir = os.environ.get("QUANTIFY_DATADIR")
    if env_datadir:
        datadir = Path(env_datadir).expanduser().resolve()
    else:
        datadir = (Path.home() / "quantify-data").resolve()

    if verbose:
        print(f"Data will be saved in:\n{datadir}")

    return datadir


def gen_tuid(time_stamp: datetime.datetime | None = None) -> TUID:
    """Generates a :class:`~quantify.data.types.TUID` based on current time.

    Parameters
    ----------
    time_stamp
        Optional, can be passed to ensure the tuid is based on a specific time.

    Returns
    -------
    :
        Timestamp based uid.

    """
    if time_stamp is None:
        time_stamp = datetime.datetime.now()
    # time_stamp gives microseconds by default
    date_time, micro = time_stamp.strftime("%Y%m%d-%H%M%S-.%f").split(".")
    # this ensures the string is formatted correctly as some systems return 0 for micro
    date_time = f"{date_time}{int(int(micro) / 1000):03d}-"
    # the tuid is composed of the timestamp and a 6 character uuid.
    tuid = TUID(date_time + str(uuid4())[:6])

    return tuid


def get_datadir() -> str:
    """Returns the current data directory.

    The data directory can be changed using
    :func:`~quantify.data.handling.set_datadir`.

    Returns
    -------
    :
        The current data directory.

    """
    set_datadir_import = "from " + this.__name__ + " import set_datadir"

    if this._datadir is None or not os.path.isdir(this._datadir):
        raise NotADirectoryError(
            "The datadir is not valid. Please set the datadir after importing Quantify."
            "\nWe recommend to settle for a single common data directory for all \n"
            "notebooks/experiments within your measurement setup/PC.\n"
            "E.g. '~/quantify-data' (unix), or 'D:\\Data\\quantify-data' (Windows).\n"
            "The datadir can be changed as follows:\n\n"
            f"    {set_datadir_import}\n"
            "    set_datadir('path_to_datadir')",
        )

    return this._datadir


def set_datadir(datadir: Path | str | None = None) -> None:
    """Sets the data directory.

    Parameters
    ----------
    datadir
        Path of the data directory. If set to ``None``, resets the datadir to the
        default datadir (``<top_level>/data``)

    """
    if datadir is None:
        datadir = default_datadir()
    elif isinstance(datadir, str) and datadir != "":
        datadir = Path(datadir).expanduser().resolve()
    elif isinstance(datadir, Path):
        datadir = datadir.expanduser().resolve()

    if not os.path.isdir(datadir):
        os.mkdir(datadir)

    this._datadir = datadir  # type: ignore


def locate_experiment_container(tuid: TUID, datadir: Path | str | None = None) -> str:
    """Returns the path to the experiment container of the specified tuid.

    Parameters
    ----------
    tuid
        A :class:`~quantify.data.types.TUID` string. It is also possible to specify
        only the first part of a tuid.
    datadir
        Path of the data directory. If ``None``, uses :meth:`~get_datadir` to determine
        the data directory.


    Returns
    -------
    :
        The path to the experiment container

    Raises
    ------
    FileNotFoundError
        Experiment container not found.

    """
    if datadir is None:
        datadir = get_datadir()

    daydir = os.path.join(datadir, tuid[:8])

    # This will raise a file not found error if no data exists on the specified date
    exp_folders = list(filter(lambda x: tuid in x, os.listdir(daydir)))
    if len(exp_folders) == 0:
        raise FileNotFoundError(f"File with tuid: {tuid} was not found.")

    # We assume that the length is 1 as tuid is assumed to be unique
    exp_folder = exp_folders[0]

    return os.path.join(daydir, exp_folder)


def _locate_experiment_file(
    tuid: TUID,
    datadir: Path | str | None = None,
    name: str = DATASET_NAME,
) -> str:
    exp_container = locate_experiment_container(tuid=tuid, datadir=datadir)
    return os.path.join(exp_container, name)


def load_dataset(
    tuid: TUID,
    datadir: Path | str | None = None,
    name: str = DATASET_NAME,
) -> xr.Dataset:
    """Loads a dataset specified by a tuid.

    .. tip::

        This method also works when specifying only the first part of a
        :class:`~quantify.data.types.TUID`.

    .. note::

        This method uses :func:`~.load_dataset` to ensure the file is closed after
        loading as datasets are intended to be immutable after performing the initial
        experiment.

    Parameters
    ----------
    tuid
        A :class:`~quantify.data.types.TUID` string. It is also possible to specify
        only the first part of a tuid.
    datadir
        Path of the data directory. If ``None``, uses :meth:`~get_datadir` to determine
        the data directory.
    name
        Name of the dataset.

    Returns
    -------
    :
        The dataset.

    Raises
    ------
    FileNotFoundError
        No data found for specified date.

    """
    return load_dataset_from_path(_locate_experiment_file(tuid, datadir, name))


def load_dataset_from_path(path: Path | str) -> xr.Dataset:
    """Loads a :class:`~xarray.Dataset` with a specific engine preference.

    Before returning the dataset :meth:`AdapterH5NetCDF.recover()
    <quantify.data.dataset_adapters.AdapterH5NetCDF.recover>` is applied.

    This function tries to load the dataset until success with the following engine
    preference:

    - ``"h5netcdf"``
    - ``"netcdf4"``
    - No engine specified (:func:`~xarray.load_dataset` default)

    Parameters
    ----------
    path
        Path to the dataset.

    Returns
    -------
    :
        The loaded dataset.

    """  # pylint: disable=line-too-long
    exceptions = []
    engines = ["h5netcdf", "netcdf4", None]
    # engine is declared here otherwise pyright returns an errors as the variable
    # `engine` might be unbound (instead of just in the for loop)
    engine: str | None = engines[0]
    for engine in engines:
        try:
            dataset = xr.load_dataset(path, engine=engine)
        except Exception as exception:
            exceptions.append(exception)
        else:
            # Only quantify_dataset_version=>2.0.0 requires the adapter
            if "quantify_dataset_version" in dataset.attrs:
                dataset = da.AdapterH5NetCDF.recover(dataset)
            return dataset

    # Do not let exceptions pass silently
    # the `exception` variable gets declared before the for loop to specify its type
    # to pyright
    exception: Exception | None = None
    for exception, engine in zip(exceptions, engines[: engines.index(engine)]):
        print(
            f"Failed loading dataset with '{engine}' engine. "
            f"Raised '{exception.__class__.__name__}':\n    {exception}",
        )
    # raise the last exception
    raise exception  # type: ignore


def load_quantities_of_interest(tuid: TUID, analysis_name: str) -> dict:
    """Given an experiment TUID and the name of an analysis previously run on it,
    retrieves the corresponding "quantities of interest" data.

    Parameters
    ----------
    tuid
        TUID of the experiment.
    analysis_name
        Name of the Analysis from which to load the data.

    Returns
    -------
    :
        A dictionary containing the loaded quantities of interest.

    """
    # Get Analysis directory from TUID
    exp_folder = Path(locate_experiment_container(tuid, get_datadir()))
    analysis_dir = exp_folder / f"analysis_{analysis_name}"

    if not analysis_dir.is_dir():
        raise FileNotFoundError("Analysis not found in current experiment.")

    # Load JSON file and return
    with open(
        os.path.join(analysis_dir, QUANTITIES_OF_INTEREST_NAME),
        encoding="utf-8",
    ) as file:
        quantities_of_interest = json.load(file)

    return quantities_of_interest


def load_processed_dataset(tuid: TUID, analysis_name: str) -> xr.Dataset:
    """Given an experiment TUID and the name of an analysis previously run on it,
    retrieves the processed dataset resulting from that analysis.

    Parameters
    ----------
    tuid
        TUID of the experiment from which to load the data.
    analysis_name
        Name of the Analysis from which to load the data.

    Returns
    -------
    :
        A dataset containing the results of the analysis.

    """
    # Get Analysis directory from TUID
    exp_folder = Path(locate_experiment_container(tuid, get_datadir()))
    analysis_dir = exp_folder / f"analysis_{analysis_name}"

    if not analysis_dir.is_dir():
        raise FileNotFoundError("Analysis not found in current experiment.")

    # Load dataset and return
    return load_dataset_from_path(analysis_dir / PROCESSED_DATASET_NAME)


def _xarray_numpy_bool_patch(dataset: xr.Dataset) -> None:
    """Converts any attribute of :obj:`~numpy.bool_` type to a :obj:`~bool`.

    This is a patch to a bug in xarray 0.17.0.

    .. seealso::

        See issue #161 in quantify-core.
        Our (accepted) pull request https://github.com/pydata/xarray/pull/4986
        Version >0.17.0 will fix the problem but will have breaking changes,
        for now we use this patch.

    Parameters
    ----------
    dataset
        The dataset to be patched in-place.

    """

    def bool_cast_attributes(attrs: dict) -> None:
        for attr_name, attr_val in attrs.items():
            if isinstance(attr_val, np.bool_):
                # cast to bool to avoid xarray 0.17.0 type exception
                # for engine="h5netcdf"
                attrs[attr_name] = bool(attr_val)

    for data_array in dataset.variables.values():
        bool_cast_attributes(data_array.attrs)

    bool_cast_attributes(dataset.attrs)


def write_dataset(path: Path | str, dataset: xr.Dataset) -> None:
    """Writes a :class:`~xarray.Dataset` to a file with the `h5netcdf` engine.

    Before writing the
    :meth:`~quantify.data.dataset_adapters.AdapterH5NetCDF.adapt`
    is applied.

    To accommodate for complex-type numbers and arrays ``invalid_netcdf=True`` is used.

    Parameters
    ----------
    path
        Path to the file including filename and extension
    dataset
        The :class:`~xarray.Dataset` to be written to file.

    """  # pylint: disable=line-too-long
    _xarray_numpy_bool_patch(dataset)  # See issue #161 in quantify-core
    # Only quantify_dataset_version=>2.0.0 requires the adapter
    if "quantify_dataset_version" in dataset.attrs:
        dataset = da.AdapterH5NetCDF.adapt(dataset)
    dataset.to_netcdf(path, engine="h5netcdf", invalid_netcdf=True)


def load_snapshot(
    tuid: TUID,
    datadir: Path | str | None = None,
    list_to_ndarray: bool = False,
    file: str = "snapshot.json",
) -> dict[str, Any]:
    """Loads a snapshot by tuid, supporting both compressed and uncompressed files.

    Parameters
    ----------
    tuid
        A :class:`~quantify.data.types.TUID` string. It is also possible to specify
        only the first part of a tuid.
    datadir
        Path of the data directory. If ``None``, uses :meth:`~get_datadir` to determine
        the data directory.
    list_to_ndarray
        Uses an internal DecodeToNumpy decoder which allows a user to automatically
        convert a list to numpy array during deserialization of the snapshot.
    file
        Base filename to load (default: "snapshot.json")

    Returns
    -------
    dict[str, Any]
        The loaded snapshot data.

    Raises
    ------
    FileNotFoundError
        If no snapshot file (compressed or uncompressed) can be found.

    """
    exp_container = locate_experiment_container(tuid=tuid, datadir=datadir)
    path = Path(exp_container) / file

    if path.exists():
        try:
            with open(path, encoding="utf-8") as snap:
                return json.load(
                    snap, cls=DecodeToNumpy, list_to_ndarray=list_to_ndarray
                )
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON file at {path}.") from e

    for ext in [".bz2", ".gz", ".xz"]:
        compressed_path = path.parent / f"{path.name}{ext}"
        if compressed_path.exists():
            data = load_json(compressed_path)
            if list_to_ndarray:
                return json.loads(
                    json.dumps(data), cls=DecodeToNumpy, list_to_ndarray=True
                )
            return data  # type: ignore

    raise FileNotFoundError(f"No snapshot file found at {path} or compressed variants")


def create_exp_folder(
    tuid: TUID,
    name: str | None = None,
    datadir: Path | str | None = None,
) -> str:
    """Creates an empty folder to store an experiment container.

    If the folder already exists, simply returns the experiment folder corresponding to
    the :class:`~quantify.data.types.TUID`.

    Parameters
    ----------
    tuid
        A timestamp based human-readable unique identifier.
    name
        Optional name to identify the folder.
    datadir
        path of the data directory.
        If ``None``, uses :meth:`~get_datadir` to determine the data directory.

    Returns
    -------
    :
        Full path of the experiment folder following format:
        ``/datadir/YYYYmmDD/YYYYmmDD-HHMMSS-sss-******-name/``.

    """
    TUID.is_valid(tuid)

    if datadir is None:
        datadir = get_datadir()
    exp_folder = os.path.join(datadir, tuid[:8], tuid)
    if name:
        exp_folder += "-" + name

    os.makedirs(exp_folder, exist_ok=True)
    return exp_folder


# pylint: disable=too-many-locals
def initialize_dataset(
    settable_pars: Iterable,
    setpoints: list[np.ndarray],
    gettable_pars: Iterable,
) -> xr.Dataset:
    """Initialize an empty dataset based on settable_pars, setpoints and gettable_pars.

    Parameters
    ----------
    settable_pars
        A list of M settables.
    setpoints
        An (M*N) array.
    gettable_pars
        A list of gettables.


    Returns
    -------
    :
        The dataset.

    """
    darrs = []
    coords = []
    for i, setpar in enumerate(settable_pars):
        attrs = {
            "name": _generate_name(setpar),
            "long_name": _generate_long_name(setpar),
            "units": setpar.unit,
            "batched": _is_batched(setpar),
        }
        if attrs["batched"] and hasattr(setpar, "batch_size"):
            attrs["batch_size"] = setpar.batch_size
        coords.append(f"x{i}")
        darrs.append(xr.DataArray(data=setpoints[i], name=coords[-1], attrs=attrs))

    numpoints = len(setpoints[0])
    j = 0
    for getpar in gettable_pars:
        # it's possible for one Gettable to return multiple axes. to handle this, zip
        # the axis info together
        # so we can iterate through when defining the axis in the dataset
        if not isinstance(getpar.name, list):
            itrbl = zip([getpar.name], [getpar.label], [getpar.unit])
        else:
            itrbl = zip(getpar.name, getpar.label, getpar.unit)

        count = 0
        for idx, info in enumerate(itrbl):
            attrs = {
                "name": info[0],
                "long_name": info[1],
                "units": info[2],
                "batched": _is_batched(getpar),
            }
            if attrs["batched"] and hasattr(getpar, "batch_size"):
                attrs["batch_size"] = getpar.batch_size
            empty_arr = np.empty(numpoints)
            empty_arr[:] = np.nan
            darrs.append(
                xr.DataArray(
                    data=empty_arr,
                    name=f"y{j + idx}",
                    attrs=attrs,
                ),
            )
            count += 1
        j += count

    dataset = xr.merge(darrs)
    dataset = dataset.set_coords(coords)
    # xarray>=0.18.0 tries to combine attrs which we do not want at all
    dataset.attrs = {}
    dataset.attrs["tuid"] = gen_tuid()
    return dataset


def grow_dataset(dataset: xr.Dataset) -> xr.Dataset:
    """Resizes the dataset by doubling the current length of all arrays.

    Parameters
    ----------
    dataset
        The dataset to resize.


    Returns
    -------
    :
        The resized dataset.

    """
    darrs = []

    # coords will also be grown
    for vname in dataset.variables:
        data = dataset[vname].values
        darrs.append(
            xr.DataArray(
                name=dataset[vname].name,
                data=np.pad(data, (0, len(data)), "constant", constant_values=np.nan),
                attrs=dataset[vname].attrs,
            ),
        )
    coords = tuple(dataset.coords.keys())
    dataset = dataset.drop_dims(["dim_0"])
    merged_data_arrays = xr.merge(darrs)
    merged_data_arrays.attrs = {}  # xarray>=0.18.0 tries to merge attrs
    dataset = dataset.merge(merged_data_arrays)
    dataset = dataset.set_coords(coords)
    return dataset


def trim_dataset(dataset: xr.Dataset) -> xr.Dataset:
    """Trim NaNs from a dataset, useful in the case of a dynamically
    resized dataset (e.g. adaptive loops).

    Parameters
    ----------
    dataset
        The dataset to trim.

    Returns
    -------
    :
        The dataset, trimmed and resized if necessary or unchanged.

    """
    coords = tuple(dataset.coords.keys())
    for i, val in enumerate(reversed(dataset["y0"].values)):
        if not np.isnan(val):
            finish_idx = len(dataset["y0"].values) - i
            darrs = []
            # coords will also be trimmed
            for vname in dataset.variables:
                data = dataset[vname].values[:finish_idx]
                darrs.append(
                    xr.DataArray(
                        name=dataset[vname].name,
                        data=data,
                        attrs=dataset[vname].attrs,
                    ),
                )
            dataset = dataset.drop_dims(["dim_0"])
            merged_data_arrays = xr.merge(darrs)
            merged_data_arrays.attrs = {}  # xarray>=0.18.0 tries to merge attrs
            dataset = dataset.merge(merged_data_arrays)
            dataset = dataset.set_coords(coords)
            break

    return dataset


def is_dataset_v2(dataset: xr.Dataset) -> bool:
    """Tell whether a dataset is a dataset v2 or a legacy dataset.

    A dataset v2, as made by :func:`~initialize_dataset_v2` and filled by
    :class:`~quantify.measurement.control.MeasurementControl` with
    ``return_dataset_v2=True``, has:

    - the dimension ``mc_point``, with one entry per point of the sweep;
    - the settables as the coordinates ``x0``, ``x1``, ... along ``mc_point``;
    - one data variable per acquisition channel, usually complex, which can have
      more dimensions after ``mc_point`` (for example ``acq_index_<channel>`` or the
      samples of a trace).

    A legacy dataset uses the dimension ``dim_0`` instead.

    The check uses the attribute ``dataset_v2`` that :func:`~initialize_dataset_v2`
    sets. Unlike ``mc_point`` it stays when the dataset is reshaped, for example by
    :func:`~to_gridded_dataset`. A dataset without the attribute (made before it
    existed) is a dataset v2 if it has the dimension ``mc_point``. Both are there from
    the moment the dataset is made, also before any channel is added. The names of
    the data variables cannot be used: a channel can have any name (also ``"y0"``),
    and a dataset v2 of a run that stopped before the first acquisition has no
    channels.

    Parameters
    ----------
    dataset
        The dataset to check.

    Returns
    -------
    :
        ``True`` for a dataset v2, ``False`` otherwise.

    """
    marker = dataset.attrs.get(DATASET_V2_ATTR)
    if marker is not None:
        # After saving and loading, the value is a numpy boolean.
        return bool(marker)
    return MC_POINT_DIM in dataset.dims


# Acquisition protocols whose values are not a voltage (states, counts, times), so
# they cannot be a transmission S21.
_NOT_S21_PROTOCOLS = (
    "ThresholdedAcquisition",
    "WeightedThresholdedAcquisition",
    "TriggerCount",
    "ThresholdedTriggerCount",
    "DualThresholdedTriggerCount",
    "Timetag",
    "TimetagTrace",
)


def get_s21(dataset: xr.Dataset, channel: Hashable | None = None) -> xr.DataArray:
    """Give the complex transmission S21 of one channel, from either dataset format.

    This is the signal that most analyses start from. It works on a legacy dataset
    and on a dataset v2 (see :func:`~is_dataset_v2`), and gives the same result for
    both, so an analysis can be written once:

    - **Dataset v2**: the channel itself, which already holds the complex values.
    - **Legacy dataset**: S21 is rebuilt from ``y0`` and ``y1``, as the analyses do.
      If ``y1`` has the unit ``deg``, they are the magnitude and the phase, otherwise
      the real and imaginary part (I and Q). A dataset with only ``y0`` gives ``y0``
      itself. Further variables (``y2``, ...) are not used.

    The result is along ``mc_point`` for both formats: the ``dim_0`` of a legacy
    dataset is renamed. The coordinates (for example ``x0``) and the other
    dimensions of the channel are kept. In an old legacy dataset ``x0``, ``x1``, ...
    can be variables; they are given as coordinates too. It gets the attributes
    ``name="S21"``, ``long_name="Transmission $S_{21}$"`` and the ``units`` of the
    channel (of ``y0`` for a legacy dataset). The other attributes of a dataset v2
    channel, such as ``acq_protocol``, are kept.

    Parameters
    ----------
    dataset
        A legacy dataset or a dataset v2.
    channel
        Which channel to give. For a dataset v2 the name of the channel; an integer
        finds the channel with that number as its name (``0`` finds ``"0"``). If
        ``None``, the dataset must have exactly one channel. A legacy dataset only
        gives channel ``0`` (``y0``, ``y1``), so there it can be ``None`` or ``0``.

    Returns
    -------
    :
        The complex S21, or the real ``y0`` of a legacy dataset that has only ``y0``.

    Raises
    ------
    ValueError
        If the channel is not in the dataset, if ``channel`` is ``None`` and the
        dataset does not have exactly one channel, or if the channel of a dataset v2
        is not a voltage (for example thresholded states or trigger counts).

    """
    if is_dataset_v2(dataset):
        s21 = _s21_v2(dataset, channel)
    else:
        s21 = _s21_legacy(dataset, channel)
    s21.attrs.update(name="S21", long_name="Transmission $S_{21}$")
    s21.name = "S21"
    return s21


def _s21_v2(dataset: xr.Dataset, channel: Hashable | None) -> xr.DataArray:
    """The channel of a dataset v2 for :func:`~get_s21`."""
    names = [str(name) for name in dataset.data_vars]
    if channel is None:
        if len(names) != 1:
            raise ValueError(
                f"The dataset has the channels {names}, so pass the one to use as "
                "`channel`."
            )
        name = names[0]
    else:
        name = str(channel)
        if name not in names:
            raise ValueError(
                f"Channel {name!r} is not in the dataset. The channels are {names}."
            )
    protocol = dataset[name].attrs.get("acq_protocol")
    if protocol in _NOT_S21_PROTOCOLS:
        raise ValueError(
            f"Channel {name!r} holds {protocol} values, which are not a voltage, so "
            "it has no S21."
        )
    s21 = dataset[name].copy()
    s21.attrs.setdefault("units", "")
    return s21


def _s21_legacy(dataset: xr.Dataset, channel: Hashable | None) -> xr.DataArray:
    """The S21 of a legacy dataset, rebuilt from y0 and y1."""
    if channel is not None and channel != 0:
        raise ValueError(
            f"A legacy dataset only gives channel 0 (y0, y1), not {channel!r}."
        )
    if "y0" not in dataset.data_vars:
        raise ValueError("The dataset has no variable y0.")
    # Old legacy datasets hold the settables x0, x1, ... as variables. As
    # coordinates they are kept in S21, as in any other dataset.
    settables = [name for name in dataset.data_vars if re.fullmatch(r"x\d+", str(name))]
    y0 = dataset.set_coords(settables)["y0"]
    if "y1" not in dataset.data_vars:
        s21 = y0.copy()
    elif dataset["y1"].attrs.get("units") == "deg":
        s21 = y0 * np.exp(1j * np.deg2rad(dataset["y1"]))
    else:
        s21 = y0 + 1j * dataset["y1"]
    s21.attrs = {"units": y0.attrs.get("units", "")}
    if "dim_0" in s21.dims:
        s21 = s21.rename({"dim_0": MC_POINT_DIM})
    return s21


def channels_of_device_element(
    dataset: xr.Dataset, device_element: str
) -> list[Hashable]:
    """Give the channels of a dataset v2 that measure one device element.

    The name must match completely, so ``"q1"`` does not find a channel of ``"q10"``.
    A channel without the attribute ``device_elements`` is skipped.

    Parameters
    ----------
    dataset
        A dataset v2.
    device_element
        The name of the device element, for example ``"q0"``.

    Returns
    -------
    :
        The names of the channels, in the order of the dataset, so ``dataset[name]`` is
        the channel. Empty if no channel measures the device element, which the caller
        can treat as an error.

    """
    return [
        name
        for name, channel in dataset.data_vars.items()
        if device_element in _device_elements_of(channel)
    ]


def _device_elements_of(channel: xr.DataArray) -> list[str]:
    """The device elements of a channel as a list."""
    device_elements = channel.attrs.get("device_elements", [])
    # After a dataset is saved and loaded, a list with one device element comes back
    # as the text itself, and an empty list as an empty array.
    if isinstance(device_elements, str):
        return [device_elements]
    return list(device_elements)


def split_complex(values: xr.DataArray, real_imag: bool = True) -> xr.Dataset:
    """Split complex values into two real variables, for example to plot them.

    This is the opposite of :func:`~get_s21`, which builds the complex values. It
    works on one channel, for example the result of :func:`~get_s21` or a channel of
    a dataset v2:

    - with ``real_imag=True`` the variables are ``"I"`` (the real part) and ``"Q"``
      (the imaginary part), both with the units of ``values``;
    - with ``real_imag=False`` they are ``"Magnitude"``, with the units of
      ``values``, and ``"Phase"``, in ``deg``.

    Values that are not complex, such as thresholded states or trigger counts, are
    already real, so they are given as one variable, with the name of ``values``.

    The dimensions and coordinates of ``values`` are kept. Each variable gets the
    attributes ``long_name``, which is its name, and ``units``.

    Parameters
    ----------
    values
        The values of one channel.
    real_imag
        If ``True``, split into I and Q, otherwise into magnitude and phase.

    Returns
    -------
    :
        A dataset with the two real variables, or with ``values`` itself if it is not
        complex.

    """
    units = values.attrs.get("units", "")
    if not np.iscomplexobj(values):
        name = values.name if values.name is not None else "values"
        return values.to_dataset(name=name)
    if real_imag:
        parts = {"I": (values.real, units), "Q": (values.imag, units)}
    else:
        phase = np.rad2deg(np.arctan2(values.imag, values.real))
        parts = {"Magnitude": (np.abs(values), units), "Phase": (phase, "deg")}
    split = xr.Dataset({name: part for name, (part, _) in parts.items()})
    for name, (_, part_units) in parts.items():
        split[name].attrs = {"long_name": name, "units": part_units}
    return split


# Protocols of which a legacy dataset has one real variable, also if the instrument
# gives complex numbers (see MeasurementControl._reshape_data).
_REAL_VALUED_PROTOCOLS = ("TriggerCount", "Timetag", "ThresholdedAcquisition")


def _to_legacy_dataset(dataset: xr.Dataset) -> xr.Dataset:
    """Give the data as the real variables ``y0``, ``y1``, ... of a legacy dataset.

    Analyses of a real signal, such as a fit of a cosine or the search for an
    optimum, read the variable ``y0`` of a legacy dataset. This gives them the same
    variables for a dataset v2 (see :func:`~is_dataset_v2`), so they can be written
    once:

    - **Legacy dataset**: the dataset itself, not changed.
    - **Dataset v2**: the channels become the variables ``y0``, ``y1``, ... A channel
      that had an integer as its name, which its attribute ``acq_channel`` keeps,
      counts by that integer and comes before the channels with a text name, which
      are sorted by name.
      :class:`~quantify.measurement.MeasurementControl` sorts the channels of each
      gettable by name for a legacy dataset, one gettable after the other, so the
      order is the same if all channels come from one gettable. A complex channel
      gives two, made with
      :func:`~split_complex`: with the attribute ``real_imag`` of the channel
      (``True`` if it has none) they are the real and the imaginary part (I and Q),
      otherwise the magnitude and the phase in deg. So ``y0`` is the real part or the
      magnitude, as in a legacy dataset. A real channel gives one variable, and so does
      a channel of the protocol ``TriggerCount``, ``Timetag`` or
      ``ThresholdedAcquisition`` (its real part), as in a legacy dataset.

    Each variable of a dataset v2 gets the attributes ``name``, ``long_name`` and
    ``units``, as the variables of a legacy dataset have. A real channel keeps its
    ``long_name`` and ``units``, and its ``name`` if it has one. For a complex channel
    the ``name`` and the ``long_name`` are the ``long_name`` of the channel (or
    ``Channel <name>``) followed by I, Q, Magnitude or Phase, and the ``units`` are
    those of the channel (deg for the phase). The other attributes of the channel are
    left out. The coordinates (for example ``x0``) and the attributes of the dataset
    are kept, and the dimension stays ``mc_point``. The result shares its coordinates
    with the given dataset, so do not change it in place.

    Only the variables are converted, not the dimension: it stays ``mc_point`` for a
    dataset v2, where a legacy dataset has ``dim_0``. This function is a bridge for the
    analyses that still read the legacy names. Remove it when they read a dataset v2
    directly and the legacy dataset is no longer supported.

    Parameters
    ----------
    dataset
        A legacy dataset or a dataset v2.

    Returns
    -------
    :
        The dataset with real variables.

    Raises
    ------
    ValueError
        If any channel of a dataset v2 has other dimensions than ``mc_point``, for
        example the samples of a trace, or if the dataset is on a grid (see
        :func:`~to_gridded_dataset`). A legacy dataset has no such channels, and the
        variables would not be the numbered ``y0``, ``y1``, ... if one were left out.

    """
    if not is_dataset_v2(dataset):
        return dataset

    # A dataset v2 keeps the order of the acquisition, but a legacy dataset numbers the
    # channels of a gettable by name, so they are sorted here. Integers and text cannot
    # be compared, and gettables can give both, so integers come first.
    def sort_key(item):
        name = item[1].attrs.get("acq_channel", item[0])
        return (isinstance(name, str), name)

    channels = sorted(dataset.data_vars.items(), key=sort_key)
    variables = {}
    for channel, values in channels:
        if set(values.dims) != {MC_POINT_DIM}:
            raise ValueError(
                f"Channel {str(channel)!r} has the dimensions {values.dims}, but only "
                f"{MC_POINT_DIM!r} can be turned into a real variable."
            )
        label = values.attrs.get("long_name", f"Channel {channel}")
        protocol = values.attrs.get("acq_protocol")
        if np.iscomplexobj(values) and protocol not in _REAL_VALUED_PROTOCOLS:
            real_imag = bool(values.attrs.get("real_imag", True))
            for part, part_values in split_complex(values, real_imag).data_vars.items():
                attrs = {
                    "name": f"{label} {part}",
                    "long_name": f"{label} {part}",
                    "units": part_values.attrs["units"],
                }
                variables[f"y{len(variables)}"] = part_values.assign_attrs(attrs)
        else:
            attrs = {
                "name": values.attrs.get("name", label),
                "long_name": label,
                "units": values.attrs.get("units", ""),
            }
            variables[f"y{len(variables)}"] = xr.DataArray(
                values.real.variable.copy(), coords=values.coords, attrs=attrs
            )
    return dataset.drop_vars(list(dataset.data_vars)).assign(variables)


def initialize_dataset_v2(
    settable_pars: Iterable,
    setpoints: Iterable[np.ndarray],
    *,
    experiment_attrs: dict[str, Any] | None = None,
) -> xr.Dataset:
    """Initialize an empty dataset v2 based on settable_pars and setpoints.

    This is the dataset v2 version of :func:`~initialize_dataset`. All points of the
    sweep share one dimension, ``mc_point``, which has one entry per setpoint and no
    coordinate of its own. The settables are stored as the coordinates ``x0``, ``x1``
    and so on, along this dimension. They get the same attributes as in
    :func:`~initialize_dataset`: ``name``, ``long_name``, ``units``, ``batched`` and,
    for a batched settable that has one, ``batch_size``.

    The dataset has no data variables yet. The channels are only known after the
    first acquisition, so they are added later with :func:`~add_channels_v2`. Nothing
    is measured or filled in here.

    Parameters
    ----------
    settable_pars
        A list of M settables.
    setpoints
        M arrays with N setpoints each, one array per settable. A 2D array with M
        rows also works. The values are copied. For a sweep of which the length is
        not known (for example an adaptive sweep), pass a few points or none, and
        use :func:`~grow_dataset_v2` and :func:`~trim_dataset_v2`.
    experiment_attrs
        Extra attributes for the dataset, for example the name of the experiment.
        They are stored next to the ``tuid``.

    Returns
    -------
    :
        The dataset, with a new ``tuid`` and ``dataset_v2 = True`` in its attributes.
        ``dataset_v2`` marks it as a dataset v2, also after it is reshaped and has no
        ``mc_point`` any more (for example onto a grid). After saving and loading,
        its value is a numpy boolean.

    Raises
    ------
    ValueError
        If there are no settables, if the number of setpoint arrays is not equal to
        the number of settables, if a setpoint array is not one-dimensional, if the
        setpoint arrays do not all have the same length, or if ``experiment_attrs``
        has a ``tuid`` or ``dataset_v2`` key.

    """
    if experiment_attrs is not None and "tuid" in experiment_attrs:
        raise ValueError(
            "experiment_attrs cannot have a 'tuid' key, because every dataset gets "
            "a new tuid."
        )
    if experiment_attrs is not None and DATASET_V2_ATTR in experiment_attrs:
        raise ValueError(
            f"experiment_attrs cannot have a {DATASET_V2_ATTR!r} key, because it "
            "marks every dataset v2."
        )
    settables = list(settable_pars)
    points_per_settable = _copy_setpoints(settables, setpoints)
    coords = {
        f"x{i}": xr.Variable(
            (MC_POINT_DIM,), points, attrs=_settable_coordinate_attrs(settable)
        )
        for i, (settable, points) in enumerate(zip(settables, points_per_settable))
    }
    attrs = {
        "tuid": gen_tuid(),
        DATASET_V2_ATTR: True,
        **deepcopy(dict(experiment_attrs or {})),
    }
    return xr.Dataset(coords=coords, attrs=attrs)


def _copy_setpoints(settables: list, setpoints: Iterable) -> list[np.ndarray]:
    """Check the setpoints against the settables and return a copy of each array."""
    if not settables:
        raise ValueError("At least one settable is needed to make a dataset v2.")
    arrays = [np.array(points) for points in setpoints]
    if any(array.ndim != 1 for array in arrays):
        raise ValueError(
            "Each setpoint array must be one-dimensional. Give one array per settable."
        )
    if len(arrays) != len(settables):
        raise ValueError(
            f"Got {len(settables)} settables but {len(arrays)} setpoint arrays. "
            "Give one setpoint array per settable."
        )
    if len({len(array) for array in arrays}) > 1:
        raise ValueError("All setpoint arrays must have the same number of points.")
    return arrays


def _settable_coordinate_attrs(settable: Any) -> dict[str, Any]:
    """Make the attributes of the coordinate that holds the setpoints of a settable.

    These are the same attributes that :func:`~initialize_dataset` gives to its ``x``
    variables.
    """
    attrs: dict[str, Any] = {
        "name": _generate_name(settable),
        "long_name": _generate_long_name(settable),
        "units": settable.unit,
        "batched": _is_batched(settable),
    }
    if attrs["batched"] and hasattr(settable, "batch_size"):
        attrs["batch_size"] = settable.batch_size
    return attrs


def add_channels_v2(
    dataset: xr.Dataset,
    acquisitions: xr.Dataset | Iterable[xr.Dataset],
    *,
    batched: bool = False,
) -> xr.Dataset:
    """Add empty channel variables to a dataset v2, using acquisitions as example.

    The channels of a measurement are only known after the first acquisition, so
    :func:`~initialize_dataset_v2` cannot add them. This function reads the channels
    from the result of one acquisition per gettable and adds one variable per channel
    to the dataset. The new variables only hold NaN. No measured values are written
    here.

    Each channel gets the attributes ``long_name`` and ``units`` from its attribute
    ``acq_protocol``: ``Voltage <name>`` and ``V`` for the integration and trace
    protocols, ``State <name>`` and no units for the thresholded protocols, and
    ``Counts <name>`` and no units for ``TriggerCount``. Any other channel gets its
    name as ``long_name`` and no units. Attributes that the acquisition already has
    are kept. Only text names can be saved to disk, so an integer name such as ``0``
    becomes the text ``"0"``. The original name is kept, with its type, in the attribute
    ``acq_channel``. The other attributes of each channel are copied, and the type of
    the values is taken from the acquisition, except that integer and boolean values
    become floats, because only float and complex values can hold NaN.

    In an iterative measurement an acquisition holds the data of one
    point, and the dimensions of a channel are ``mc_point`` followed by the dimensions
    that the channel has in the acquisition. When the point has only one acquisition,
    its acquisition index dimension (``acq_index_<channel>``, of length 1) is left
    out, so the channel has the same dimensions as in a batched measurement: only
    ``mc_point``, plus for example the time axis of a trace. In a batched measurement
    (``batched=True``) an acquisition holds one value per point in every channel, so
    a channel has no dimension besides ``mc_point``. The acquisition dimensions are
    then the sweep itself, and their coordinates are not stored.

    The index of an acquisition dimension (for example the time axis of a trace) is
    the same for every point, so it is copied once, with its real values. Every other
    coordinate of the acquisition (for example ``amp``) can have another value at
    every point, so it gets its own values per point: its dimensions are ``mc_point``
    followed by its own dimensions, or only ``mc_point`` when ``batched`` is true. A
    text coordinate, for example ``quadrature`` with the values ``"X"`` and ``"Y"``, is
    a label and is stored once too: it has the dimensions of the acquisition without
    ``mc_point``, the values of the first point, and the unicode type of the width of
    its longest value.

    Parameters
    ----------
    dataset
        A dataset v2 without channels, for example from
        :func:`~initialize_dataset_v2`.
    acquisitions
        The result of one acquisition, or a list with one result per gettable, each
        with one data variable per channel. For example the dataset that a
        ``ScheduleGettable`` returns for one point when it is made with
        ``return_xarray=True``. Its values are not used.
    batched
        ``True`` if every channel of the acquisitions holds one value per point of the
        sweep, as in a batched measurement. ``False`` if the acquisitions hold the
        data of one point.

    Returns
    -------
    :
        A new dataset with the channels and the coordinates of the acquisition
        added. The given dataset is not changed.

    Raises
    ------
    ValueError
        If an acquisition is not an xarray dataset or the acquisitions have no data
        variables, if the dataset has no ``mc_point`` dimension or already has
        channels, if a name in the acquisitions (a channel, a coordinate or a
        dimension) is already used in the dataset, if two gettables give the same
        channel or channel names that are equal once integer names are text, if the
        acquisitions cannot be combined, if a channel has values that cannot be stored
        as NaN (for example text), if a coordinate has values that are not text or
        numbers (for example dates), or if a coordinate cannot be stored per point of
        a batched measurement.

    """
    _sweep_length(dataset)
    renamed = _text_named_acquisitions(_as_acquisition_list(acquisitions))
    _check_acquisitions_fit(dataset, renamed)
    points = _acquisitions_to_points(renamed, batched=batched)
    return _add_channels_from_points(dataset, points)


def _as_acquisition_list(acquisitions: Any) -> list[Any]:
    """Give the acquisitions as a list, also when only one acquisition is given."""
    if isinstance(acquisitions, (list, tuple)):
        return list(acquisitions)
    return [acquisitions]


def _text_named_acquisitions(acquisitions: Iterable[Any]) -> list[xr.Dataset]:
    """Check the acquisitions of the gettables and give their channels text names."""
    owners: dict[Hashable, int] = {}
    text_names: dict[str, Hashable] = {}
    renamed = []
    for position, acquisition in enumerate(acquisitions, start=1):
        if not isinstance(acquisition, xr.Dataset):
            raise ValueError(
                "The acquisition must be an xarray.Dataset, but it is a "
                f"{type(acquisition).__name__}."
            )
        new_names = {}
        for name in acquisition.data_vars:
            if name in owners:
                raise ValueError(
                    f"Channel {name!r} is returned by gettables {owners[name]} and "
                    f"{position}. A channel can come from one gettable only."
                )
            owners[name] = position
            text_name = name if isinstance(name, str) else str(name)
            if text_name in text_names:
                raise ValueError(
                    f"Channels {text_names[text_name]!r} and {name!r} have the same "
                    "name once integer names are turned into text."
                )
            text_names[text_name] = name
            if text_name != name:
                new_names[name] = text_name
        renamed.append(_rename_channels(acquisition, new_names))
    return renamed


def _rename_channels(acquisition: xr.Dataset, new_names: dict) -> xr.Dataset:
    """Rename channels, and keep the old name of each in the attribute acq_channel."""
    if not new_names:
        return acquisition
    renamed = acquisition.rename(new_names)
    for old_name, new_name in new_names.items():
        renamed[new_name].attrs = {
            **deepcopy(renamed[new_name].attrs),
            "acq_channel": old_name,
        }
    return renamed


def _acquisitions_to_points(
    acquisitions: list[xr.Dataset], *, batched: bool
) -> xr.Dataset:
    """Give the acquisitions of all gettables as the data of points.

    Every channel, and every coordinate that is not the index of a dimension, has
    ``mc_point`` as its first dimension. An iterative acquisition is one point. A
    batched acquisition is flattened first, so the acquisitions of the gettables are
    only combined afterwards. They can then share the name of a dimension that has
    another size in each of them.
    """
    make_points = _batch_points if batched else _one_point
    return _merge_points([make_points(acquisition) for acquisition in acquisitions])


def _merge_points(pieces: list[xr.Dataset]) -> xr.Dataset:
    """Combine the points of the gettables into one dataset of points."""
    if not pieces:
        return xr.Dataset()
    if len(pieces) == 1:
        return _text_as_unicode(pieces[0])
    try:
        merged = xr.merge(pieces, join="exact", combine_attrs="drop_conflicts")
    except (xr.MergeError, ValueError) as error:
        raise ValueError(
            f"The acquisitions of the gettables cannot be combined: {error}"
        ) from error
    return _text_as_unicode(merged)


def _text_as_unicode(points: xr.Dataset) -> xr.Dataset:
    """Give the text coordinates of the points a fixed-width unicode type.

    The instrument coordinator gives text as ``object`` arrays. Unicode text has the
    width of its longest value and can be saved by every supported version of xarray.
    An ``object`` array that holds anything else than text, for example NaN, is kept.
    """
    text = {
        name: coord.variable.astype(str, keep_attrs=True)
        for name, coord in points.coords.items()
        if coord.dims != (name,)
        and coord.dtype.kind == "O"
        and all(isinstance(value, str) for value in coord.values.ravel())
    }
    return points.assign_coords(text) if text else points


def _is_label(coord: xr.DataArray) -> bool:
    """Tell if a coordinate is a label: text is stored once, numbers per point."""
    return coord.dtype.kind == "U"


def _one_point(acquisition: xr.Dataset) -> xr.Dataset:
    """Give an iterative acquisition as one point: ``mc_point`` has length 1.

    An acquisition index dimension of length 1 is left out, so that a point with one
    acquisition has the same dimensions as a point of a batched acquisition.
    """
    acquisition = _without_single_acquisition_index(acquisition)
    per_point = {
        name: xr.Variable(
            (MC_POINT_DIM, *coord.dims),
            coord.values[np.newaxis],
            attrs=deepcopy(coord.attrs),
        )
        for name, coord in acquisition.coords.items()
        if coord.dims != (name,)
    }
    return acquisition.expand_dims({MC_POINT_DIM: 1}).assign_coords(per_point)


def _without_single_acquisition_index(acquisition: xr.Dataset) -> xr.Dataset:
    """Leave out the acquisition index dimensions of length 1 of the channels.

    The acquisition index dimension of a channel is named in its attribute
    ``acq_index_dim_name``, or else its name starts with ``acq_index_`` (see
    :func:`~quantify.helpers.generate_acq_channels_data.generate_acq_channels_data`).
    The index of the dimension is dropped. A coordinate along it, for example
    ``amp``, keeps its one value. Other dimensions, such as the time axis of a trace,
    and acquisition index dimensions with more than one acquisition stay.
    """
    single = set()
    for channel in acquisition.data_vars.values():
        named = channel.attrs.get("acq_index_dim_name")
        for dim in channel.dims:
            is_index = dim == named or str(dim).startswith("acq_index_")
            if is_index and acquisition.sizes[dim] == 1:
                single.add(dim)
    if not single:
        return acquisition
    index_coords = [dim for dim in single if dim in acquisition.coords]
    return acquisition.drop_vars(index_coords).squeeze(list(single))


def _batch_points(acquisition: xr.Dataset) -> xr.Dataset:
    """Give a batched acquisition as points, one for each value of a channel.

    Each channel is flattened in row-major order. The dimensions are the sweep itself,
    so the index of a dimension is dropped, and every other coordinate gets one value
    per point.
    """
    channels = {
        name: xr.DataArray(
            channel.values.reshape(-1),
            dims=[MC_POINT_DIM],
            attrs=deepcopy(channel.attrs),
        )
        for name, channel in acquisition.data_vars.items()
    }
    coords = {
        name: _flattened_coordinate(name, coord, acquisition)
        for name, coord in acquisition.coords.items()
        if coord.dims != (name,)
    }
    return xr.Dataset(channels, coords=coords)


def _flattened_coordinate(
    name: Hashable, coord: xr.DataArray, acquisition: xr.Dataset
) -> xr.Variable:
    """Give a coordinate one value per point of a batched acquisition.

    The coordinate is spread over the dimensions of every channel that has all of its
    dimensions, then flattened in the same order as that channel. If the channels
    do not agree on the value of a point, no value of the coordinate can describe
    them all, and a ValueError is raised.
    """
    flattened = [
        _flatten_over_channel(coord, channel)
        for channel in acquisition.data_vars.values()
        if set(coord.dims) <= set(channel.dims)
    ]
    if not flattened:
        raise ValueError(
            f"Coordinate {name!r} cannot be stored per point of a batched measurement, "
            f"because no channel has all of its dimensions {coord.dims}."
        )
    first = xr.Variable((MC_POINT_DIM,), flattened[0], attrs=deepcopy(coord.attrs))
    for other in flattened[1:]:
        if not first.equals(xr.Variable((MC_POINT_DIM,), other)):
            raise ValueError(
                f"Coordinate {name!r} would have another value for the same point in "
                "different channels, because their dimensions are in another order."
            )
    return first


def _flatten_over_channel(coord: xr.DataArray, channel: xr.DataArray) -> np.ndarray:
    """Spread a coordinate over the dimensions of a channel and flatten it."""
    along_channel = [dim for dim in channel.dims if dim in coord.dims]
    shape = [channel.sizes[dim] if dim in coord.dims else 1 for dim in channel.dims]
    values = coord.transpose(*along_channel).values.reshape(shape)
    return np.broadcast_to(values, channel.shape).reshape(-1).copy()


def _add_channels_from_points(dataset: xr.Dataset, points: xr.Dataset) -> xr.Dataset:
    """Add empty variables for the channels and the coordinates of the points."""
    n_points = _sweep_length(dataset)
    channels = {
        name: _empty_channel(name, channel, n_points)
        for name, channel in points.data_vars.items()
    }
    coords = {}
    for name, coord in points.coords.items():
        if coord.dims == (name,):
            # The index of an acquisition dimension is the same for every point.
            coords[name] = coord.variable.copy(deep=True)
        elif _is_label(coord):
            # A label is the same for every point too: the first point gives it.
            coords[name] = xr.Variable(
                coord.dims[1:], np.array(coord.values[0]), attrs=deepcopy(coord.attrs)
            )
        else:
            coords[name] = _empty_coordinate(name, coord, n_points)
    return dataset.copy(deep=True).assign_coords(coords).assign(channels)


def _empty_coordinate(
    name: Hashable, coord: xr.DataArray, n_points: int
) -> xr.Variable:
    """Make the variable, filled with NaN, that holds a coordinate for every point."""
    dims = (MC_POINT_DIM, *coord.dims[1:])
    shape = (n_points, *coord.shape[1:])
    return _empty_variable("Coordinate", name, coord.dtype, dims, shape, coord.attrs)


def _sweep_length(dataset: xr.Dataset) -> int:
    """Give the number of points along the ``mc_point`` dimension of a dataset v2."""
    if MC_POINT_DIM not in dataset.sizes:
        raise ValueError(
            f"The dataset has no '{MC_POINT_DIM}' dimension. Make it with "
            "initialize_dataset_v2."
        )
    return dataset.sizes[MC_POINT_DIM]


def _check_acquisitions_fit(
    dataset: xr.Dataset, acquisitions: list[xr.Dataset]
) -> None:
    """Raise a ValueError if the channels of the acquisitions cannot be added."""
    if not any(acquisition.data_vars for acquisition in acquisitions):
        raise ValueError(
            "The acquisition has no data variables, so it has no channels."
        )
    if dataset.data_vars:
        raise ValueError(
            f"The dataset already has channels: {list(dataset.data_vars)}. "
            "Channels can only be added once."
        )
    taken = set(dataset.variables) | set(dataset.sizes)
    used: set[Hashable] = set()
    for acquisition in acquisitions:
        used |= set(acquisition.variables) | set(acquisition.sizes)
    clashes = sorted(taken & used, key=str)
    if clashes:
        raise ValueError(
            f"The acquisition uses names that the dataset already has: {clashes}. "
            "Rename them in the acquisition before adding the channels."
        )


# Units and long name prefix that a channel gets from its acquisition protocol. The
# protocols that are not listed keep the channel name as the long name and no units.
_PROTOCOL_LABELS: dict[str, tuple[str, str]] = {
    "SSBIntegrationComplex": ("V", "Voltage"),
    "WeightedIntegratedSeparated": ("V", "Voltage"),
    "NumericalSeparatedWeightedIntegration": ("V", "Voltage"),
    "NumericalWeightedIntegration": ("V", "Voltage"),
    "Trace": ("V", "Voltage"),
    "ThresholdedAcquisition": ("", "State"),
    "WeightedThresholdedAcquisition": ("", "State"),
    "TriggerCount": ("", "Counts"),
}


def _empty_channel(name: Hashable, channel: xr.DataArray, n_points: int) -> xr.Variable:
    """Make the variable, filled with NaN, that holds one channel of a dataset v2."""
    dims = (MC_POINT_DIM, *channel.dims[1:])
    shape = (n_points, *channel.shape[1:])
    protocol = channel.attrs.get("acq_protocol", "")
    units, prefix = _PROTOCOL_LABELS.get(protocol, ("", ""))
    protocol_defaults = {"units": units}
    if prefix:
        protocol_defaults["long_name"] = f"{prefix} {name}"
    attrs = {"long_name": str(name), "units": "", **protocol_defaults, **channel.attrs}
    return _empty_variable("Channel", name, channel.dtype, dims, shape, attrs)


def _empty_variable(
    kind: str,
    name: Hashable,
    dtype: np.dtype,
    dims: tuple[Hashable, ...],
    shape: tuple[int, ...],
    attrs: dict[Any, Any],
) -> xr.Variable:
    """Make a variable that can hold NaN, with a copy of the attributes."""
    dtype = _nan_capable_dtype(kind, name, dtype)
    fill_value = complex(np.nan, np.nan) if dtype.kind == "c" else np.nan
    values = np.full(shape, fill_value, dtype=dtype)
    return xr.Variable(dims, values, attrs=deepcopy(attrs))


def _nan_capable_dtype(kind: str, name: Hashable, dtype: np.dtype) -> np.dtype:
    """Give the type to use for a channel or coordinate, so that it can hold NaN.

    Float and complex types are kept. Boolean and integer types become the smallest
    float type that numpy can mix with float32, for example int64 becomes float64.
    """
    if dtype.kind in "fc":
        return dtype
    if dtype.kind in "biu":
        return np.result_type(dtype, np.float32)
    raise ValueError(
        f"{kind} {name!r} has values of type {dtype}, which cannot be stored as NaN. "
        "Only boolean, integer, float and complex values are supported."
    )


def grow_dataset_v2(dataset: xr.Dataset) -> xr.Dataset:
    """Resize a dataset v2 by doubling the number of points along ``mc_point``.

    The new points hold NaN in all variables that have the ``mc_point`` dimension,
    also in the settable coordinates. A dataset with no points gets one point. This
    way an adaptive sweep, of which the length is not known, can keep growing.
    Integer settable values become floats, because they must be able to hold NaN.

    Parameters
    ----------
    dataset
        The dataset v2 to resize.

    Returns
    -------
    :
        A new dataset with the same attributes and coordinates. Changing it does
        not change the given dataset.

    Raises
    ------
    ValueError
        If the dataset has no ``mc_point`` dimension.

    """
    n_new_points = max(_sweep_length(dataset), 1)
    # keep_attrs is given here, because pad drops all attributes if the user has turned
    # off the global keep_attrs option, and changing that option would change it for
    # every thread of the process.
    grown = dataset.pad({MC_POINT_DIM: (0, n_new_points)}, keep_attrs=True)
    # Pad reuses the variables that have no mc_point dimension, so copy them.
    return grown.copy(deep=True)


def trim_dataset_v2(dataset: xr.Dataset, n_points: int) -> xr.Dataset:
    """Trim a dataset v2 to its first ``n_points`` points along ``mc_point``.

    This is useful after an adaptive sweep, when the dataset was grown further than
    needed. Unlike :func:`~trim_dataset`, it does not look for NaN values: the number
    of points to keep is given.

    Parameters
    ----------
    dataset
        The dataset v2 to trim.
    n_points
        The number of points to keep, counted from the start.

    Returns
    -------
    :
        A new dataset with the same attributes and coordinates. Changing it does
        not change the given dataset.

    Raises
    ------
    ValueError
        If the dataset has no ``mc_point`` dimension, or if ``n_points`` is below 0
        or above the number of points in the dataset.

    """
    size = _sweep_length(dataset)
    if not 0 <= n_points <= size:
        raise ValueError(
            f"n_points must be between 0 and {size}, but it is {n_points}."
        )
    return dataset.isel({MC_POINT_DIM: slice(0, n_points)}).copy(deep=True)


def index_text_labels_v2(dataset: xr.Dataset) -> xr.Dataset:
    """Make the text labels of a dataset v2 selectable with ``sel``.

    A text label, for example ``quadrature`` with the values ``"X"`` and ``"Y"`` along
    an acquisition dimension, is stored once (see :func:`~write_acquisition_v2`).
    xarray can only select by a coordinate that has an index, so this sets the index
    of every label that is along one dimension. Then, for example,
    ``dataset.sel(quadrature="X")`` works. Labels along no or several dimensions
    cannot be indexed and are left as they are. xarray does not select by two
    indexes of one dimension in one call, so a label and the index of its
    acquisition dimension cannot be given together to ``sel``. The index is not saved
    in a file.

    Parameters
    ----------
    dataset
        The dataset v2 with the labels.

    Returns
    -------
    :
        A new dataset with the indexes. The given dataset is not changed.

    """
    for name, coord in dataset.coords.items():
        if _is_label(coord) and len(coord.dims) == 1 and name not in dataset.indexes:
            dataset = dataset.set_xindex([name])
    return dataset


def write_acquisition_v2(
    dataset: xr.Dataset,
    acquisitions: Iterable[xr.Dataset],
    first_point: int,
    n_points: int,
    *,
    batched: bool,
    loop_count: int = 0,
    group_by_tags: bool = True,
) -> xr.Dataset:
    """Write the acquisitions of all gettables into points of a dataset v2.

    An acquisition is the :class:`~xarray.Dataset` that a gettable returns, for example
    a :class:`~quantify.gettables.ScheduleGettable` that was made with
    ``return_xarray=True``. The channels of all acquisitions are written into the
    points ``first_point`` to ``first_point + n_points - 1`` of the sweep.

    The first write adds the channels to the dataset, with its first point as the
    example (see :func:`~add_channels_v2`). Every later write has to give the same
    channels with the same dimensions. Every coordinate that is not the index of a
    dimension and not text, for example ``amp``, is written per point. It is not
    averaged, a new value replaces the old one. The index of a dimension and a text
    coordinate, which is a label such as ``quadrature``, are stored once, with the
    values of the first point. If a later acquisition has another value of them, or a
    coordinate that the first one did not have, a ``UserWarning`` is given and these
    are not stored. A coordinate that a later acquisition does not have stays NaN for
    its points.

    An iterative acquisition holds the data of one point and its channels keep their
    dimensions, after ``mc_point``. An acquisition index dimension of length 1 is left
    out (see :func:`~add_channels_v2`). A batched acquisition holds one value per point
    in every channel. Each channel is flattened in row-major order, so that value ``k``
    is point ``first_point + k``. This is also how the legacy conversion flattens the
    data of a batched gettable. The channel then has no dimension besides
    ``mc_point``, and a coordinate gets one value per point, spread over the dimensions
    of the channel in the same way.

    A batched gettable can also give several acquisitions for each point, for example
    two quadratures, when it tags them. The tags are the coordinates, along the first
    dimension of a channel, that have the name of a batched settable (the attribute
    ``name`` of its ``x<i>`` coordinate in the dataset). If the channels do not all
    hold ``n_points`` values and every channel has all the tags, each acquisition goes
    to the point of which the setpoints equal its tag values, in the order of the
    acquisitions. The tag values must be equal to the setpoints, exactly. Every point
    must get the same number ``k`` of acquisitions. A channel then has the dimensions
    ``mc_point`` and its acquisition dimension, which has the integer index ``0`` to
    ``k - 1``, followed by its other dimensions. Every coordinate along the acquisition
    dimension, the tags included, is stored per point and per acquisition, except text,
    which is stored once. See
    :func:`~batch_points_to_write` for the number of points a batch can hold. When
    every channel holds ``n_points`` values, the tags play no role.

    Integer channel names are turned into text, because only text names can be saved.
    The original name is kept in the attribute ``acq_channel``.

    Parameters
    ----------
    dataset
        A dataset v2 from :func:`~initialize_dataset_v2`, with or without channels.
    acquisitions
        The acquisition of each gettable, in the order of the gettables.
    first_point
        The index along ``mc_point`` of the first point that is written.
    n_points
        The number of points that are written.
    batched
        ``True`` if every channel of the acquisitions holds one value for each of the
        ``n_points`` points. ``False`` if the acquisitions hold the data of one point,
        then ``n_points`` has to be 1.
    loop_count
        The number of software averages that are already in the dataset. Above 0, the
        new values are averaged with the old ones, where the old ones are not NaN.
    group_by_tags
        If ``True``, a batch of which the channels do not all hold ``n_points`` values
        is grouped by its tags, when every channel is tagged. If ``False``, every
        batched channel has to hold exactly ``n_points`` values.

    Returns
    -------
    :
        The dataset. When this write added the channels, it is a new dataset and the
        given one is not changed. Otherwise it is the given dataset, changed in place.

    Raises
    ------
    TypeError
        If an acquisition is not an xarray dataset.
    ValueError
        If two gettables give the same channel, or channel names that are equal once
        integer names are text. If a batched channel does not hold ``n_points`` values
        and cannot be grouped by tags, or an iterative acquisition has ``n_points``
        other than 1. If the points do not fit in the dataset, or the dataset has no
        ``mc_point`` dimension. If the channels, or their dimensions, are not the ones
        that the dataset has, or if a coordinate is text in the acquisition but not in
        the dataset, or the other way round. When grouping by tags: if only some
        channels have all the tags, if a tag value matches no setpoint, if the
        setpoints of the batch are not unique, if the points get different numbers of
        acquisitions or none at all, if a coordinate is not along the acquisition
        dimension, or if a coordinate is along more than one acquisition dimension.

    """
    acquisitions = list(acquisitions)
    _check_gettables_return_datasets(acquisitions)
    renamed = _text_named_acquisitions(acquisitions)
    points = _points_to_write(
        dataset,
        renamed,
        first_point,
        n_points,
        batched=batched,
        group_by_tags=group_by_tags,
    )
    if not points.data_vars:
        raise ValueError("The acquisitions have no channels.")
    _check_number_of_points(
        points, n_points, batched=batched, group_by_tags=group_by_tags
    )
    _check_points_fit(dataset, first_point, n_points)
    if dataset.data_vars:
        _check_points_match_channels(dataset, points)
        _check_coordinates_match(dataset, points)
    else:
        _check_acquisitions_fit(dataset, renamed)
        dataset = _add_channels_from_points(dataset, points)
    _warn_if_coordinates_cannot_be_stored(dataset, points)
    stop = first_point + n_points
    for name, channel in points.data_vars.items():
        stored = dataset[name].values[first_point:stop]
        stored[...] = _soft_average(stored, channel.values, loop_count)
    for name, coord in points.coords.items():
        if coord.dims != (name,) and not _is_label(coord) and name in dataset.coords:
            dataset[name].values[first_point:stop] = coord.values
    return dataset


_TAG_HINT = (
    "Tag your values: give each acquisition a coordinate that has the name of each "
    "batched settable, or return exactly the points left in the group."
)


def batch_points_to_write(
    dataset: xr.Dataset,
    acquisitions: Iterable[xr.Dataset],
    first_point: int,  # noqa: ARG001 (the same arguments as write_acquisition_v2)
    n_points: int,
    points_left: int,
) -> int:
    """Give the number of points that a batched write of the acquisitions holds.

    A batched gettable returns the values of the points of one batch, so normally
    ``n_points`` values for each channel. This function accepts two other cases. The
    first is a gettable that tags its values: every channel has a coordinate for each
    batched settable, along its first dimension, and the coordinate has the name of
    the settable (the attribute ``name`` of its ``x<i>`` coordinate in the dataset).
    Then the number of values does not matter, because
    :func:`~write_acquisition_v2` puts each value at the point of its tag. The second
    is a gettable that returns the values of all points that are left in the group
    (see ``points_left``), without tags.

    The rules are applied in this order:

    1. Every channel has ``n_points`` values: the answer is ``n_points``. Tags play no
       role.
    2. Every channel is tagged: the answer is ``n_points``. A dataset without a
       batched settable has no tags.
    3. No channel is tagged, and every channel has the same number of values, which is
       ``points_left``: the answer is that number.

    Parameters
    ----------
    dataset
        The dataset v2 that is written, from :func:`~initialize_dataset_v2`.
    acquisitions
        The acquisition of each gettable. It is read once, so a generator is fine.
    first_point
        The index along ``mc_point`` of the first point of the batch. The rules do not
        use it. It is there for symmetry with :func:`~write_acquisition_v2`.
    n_points
        The number of points of the batch.
    points_left
        The number of points from ``first_point`` to the end of the group of points in
        which every iterative settable keeps its value. This is the rest of the sweep
        when no settable is iterative.

    Returns
    -------
    :
        The number of points to give to :func:`~write_acquisition_v2`.

    Raises
    ------
    TypeError
        If an acquisition is not an xarray dataset.
    ValueError
        If only some of the channels are tagged, or a channel has only some of the
        tags. Or if no channel is tagged and the channels do not all have
        ``points_left`` values.

    """
    acquisitions = list(acquisitions)
    _check_gettables_return_datasets(acquisitions)
    channels = _named_channels(acquisitions)
    if _all_channels_have_size(channels, n_points):
        return n_points
    if _all_channels_tagged(dataset, acquisitions):
        return n_points
    if {channel.size for _, channel in channels} == {points_left}:
        return points_left
    name, channel = next(c for c in channels if c[1].size != n_points)
    raise _wrong_number_of_values(name, channel.size, n_points, ask_for_tags=True)


def _named_channels(
    acquisitions: Iterable[xr.Dataset],
) -> list[tuple[Hashable, xr.DataArray]]:
    """Give the name and the data of every channel of the acquisitions."""
    return [
        (name, channel)
        for acquisition in acquisitions
        for name, channel in acquisition.data_vars.items()
    ]


def _all_channels_have_size(
    channels: list[tuple[Hashable, xr.DataArray]], size: int
) -> bool:
    return all(channel.size == size for _, channel in channels)


def _batched_tag_coordinates(dataset: xr.Dataset) -> dict[str, Hashable]:
    """Give the tags of a dataset v2: the name of each batched settable.

    The values are the names of the coordinates that hold the setpoints (``x0``,
    ``x1`` and so on). A dataset without a batched settable has no tags.
    """
    return {
        coord.attrs["name"]: name
        for name, coord in dataset.coords.items()
        if re.fullmatch(r"x\d+", str(name))
        and coord.attrs.get("batched")
        and "name" in coord.attrs
    }


def _all_channels_tagged(
    dataset: xr.Dataset, acquisitions: Iterable[xr.Dataset]
) -> bool:
    """Tell if every channel has all the tags, along its first dimension.

    Return ``False`` if no channel has any tag, or if the dataset has no tags. Raise
    a ValueError if the channels are only partly tagged.
    """
    tag_names = list(_batched_tag_coordinates(dataset))
    if not tag_names:
        return False
    found = {
        name: _count_tags(acquisition, channel, tag_names)
        for acquisition in acquisitions
        for name, channel in acquisition.data_vars.items()
    }
    if all(count == len(tag_names) for count in found.values()):
        return True
    if not any(found.values()):
        return False
    incomplete = [name for name, count in found.items() if count < len(tag_names)]
    raise ValueError(
        f"The tags {tag_names} are the names of the batched settables. Give them as "
        "coordinates along the first dimension of a channel, for all channels or for "
        f"none. These channels do not have all the tags: {incomplete}."
    )


def _count_tags(
    acquisition: xr.Dataset, channel: xr.DataArray, tag_names: list[str]
) -> int:
    """Count the tags that the acquisition has as a coordinate along a channel."""
    if not channel.dims:
        return 0
    return sum(
        name in acquisition.coords and acquisition.coords[name].dims == channel.dims[:1]
        for name in tag_names
    )


def _points_to_write(
    dataset: xr.Dataset,
    acquisitions: list[xr.Dataset],
    first_point: int,
    n_points: int,
    *,
    batched: bool,
    group_by_tags: bool,
) -> xr.Dataset:
    """Give the acquisitions as points, grouped by their tags if that is needed."""
    channels = _named_channels(acquisitions)
    # Rules 1 and 2 of batch_points_to_write: they must stay in step with that function.
    needs_tags = (
        batched
        and group_by_tags
        and not _all_channels_have_size(channels, n_points)
        and _all_channels_tagged(dataset, acquisitions)
    )
    if not needs_tags:
        return _acquisitions_to_points(acquisitions, batched=batched)
    _check_points_fit(dataset, first_point, n_points)
    return _tagged_points(dataset, acquisitions, first_point, n_points)


def _tagged_points(
    dataset: xr.Dataset,
    acquisitions: list[xr.Dataset],
    first_point: int,
    n_points: int,
) -> xr.Dataset:
    """Give tagged acquisitions as points: each goes to the point of its tag values.

    The points have the same shape as those of :func:`~_acquisitions_to_points`:
    ``mc_point`` is the first dimension of every channel and of every coordinate that
    is not the index of a dimension. The acquisitions of a point are along the next
    dimension, unless each point has only one acquisition: that dimension is left out,
    as in an iterative run (see :func:`~_without_single_acquisition_index`).
    """
    tag_coordinates = _batched_tag_coordinates(dataset)
    stop = first_point + n_points
    setpoints = _rows(
        [dataset[x].values[first_point:stop] for x in tag_coordinates.values()]
    )
    if len(set(setpoints)) != len(setpoints):
        raise ValueError(
            f"The setpoints of the batched settables {list(tag_coordinates)} are not "
            "unique within the batch, so a tag cannot tell which point it belongs to. "
            "Use a smaller batch_size, so that the setpoints of a batch differ."
        )
    pieces = [
        _grouped_points(acquisition, list(tag_coordinates), setpoints)
        for acquisition in acquisitions
        if acquisition.data_vars
    ]
    _check_one_acquisition_dimension(pieces)
    # One acquisition per point has no acquisition index dimension, as in an
    # iterative run of the same experiment.
    return _merge_points([_without_single_acquisition_index(p) for p in pieces])


def _rows(columns: list[np.ndarray]) -> list[tuple]:
    """Give the values of the arrays as one tuple per position."""
    return list(zip(*[np.asarray(column).tolist() for column in columns]))


def _grouped_points(
    acquisition: xr.Dataset, tag_names: list[str], setpoints: list[tuple]
) -> xr.Dataset:
    """Give a tagged acquisition as points, with the acquisitions grouped by point."""
    dim = next(iter(acquisition.data_vars.values())).dims[0]
    tags = _rows([acquisition[name].values for name in tag_names])
    order = _acquisitions_of_each_point(tags, setpoints, tag_names)
    channels = {
        name: xr.DataArray(
            channel.values[order],
            dims=[MC_POINT_DIM, *channel.dims],
            attrs=deepcopy(channel.attrs),
        )
        for name, channel in acquisition.data_vars.items()
    }
    return xr.Dataset(channels, coords=_grouped_coordinates(acquisition, dim, order))


def _acquisitions_of_each_point(
    tags: list[tuple], setpoints: list[tuple], tag_names: list[str]
) -> np.ndarray:
    """Give for each point the positions of its acquisitions, in the order they came.

    The result has the shape ``(number of points, number of acquisitions per point)``.
    """
    point_of_setpoint = {row: point for point, row in enumerate(setpoints)}
    unmatched = {row for row in tags if row not in point_of_setpoint}
    if unmatched:
        raise ValueError(
            f"The tag values {_listed(unmatched)} of {tag_names} match no setpoint of "
            "the batch, so they cannot be put at a point."
        )
    positions: list[list[int]] = [[] for _ in setpoints]
    for position, row in enumerate(tags):
        positions[point_of_setpoint[row]].append(position)
    numbers = sorted({len(found) for found in positions})
    if len(numbers) > 1:
        raise ValueError(
            "Grouping by tags failed: different numbers of acquisitions per point are "
            f"not supported, but the points got {numbers} acquisitions."
        )
    if numbers == [0]:
        raise ValueError(
            "Grouping by tags failed: the acquisitions have no values for the points "
            "of the batch."
        )
    return np.array(positions, dtype=np.intp)


def _listed(rows: set[tuple], limit: int = 10) -> str:
    """List the tag values, sorted, without repeats, and cut after ``limit``.

    A tag of one settable is shown as its value, a tag of several settables as a tuple.
    """
    values = [row[0] if len(row) == 1 else row for row in sorted(rows)]
    shown = ", ".join(str(value) for value in values[:limit])
    return f"[{shown}, ...]" if len(values) > limit else f"[{shown}]"


def _grouped_coordinates(
    acquisition: xr.Dataset, dim: Hashable, order: np.ndarray
) -> dict[Hashable, xr.Variable]:
    """Give the coordinates of a tagged acquisition, per point and per acquisition."""
    coords: dict[Hashable, xr.Variable] = {}
    for name, coord in acquisition.coords.items():
        if coord.dims == (name,):
            # The index of another dimension, such as a time axis, is kept as it is.
            coords[name] = coord.variable.to_base_variable()
        elif coord.dims[:1] == (dim,):
            coords[name] = xr.Variable(
                (MC_POINT_DIM, *coord.dims),
                coord.values[order],
                attrs=deepcopy(coord.attrs),
            )
        else:
            raise ValueError(
                f"Coordinate {name!r} is not along the acquisition dimension {dim!r}, "
                "so it cannot be grouped by the tags."
            )
    coords[dim] = xr.Variable((dim,), np.arange(order.shape[1]))
    return coords


def _check_one_acquisition_dimension(pieces: list[xr.Dataset]) -> None:
    """Raise a ValueError if a coordinate is along two acquisition dimensions."""
    dims_of: dict[Hashable, tuple[Hashable, ...]] = {}
    for piece in pieces:
        for name, coord in piece.coords.items():
            if coord.dims == (name,):
                continue
            first_dims = dims_of.setdefault(name, coord.dims)
            if first_dims != coord.dims:
                raise ValueError(
                    f"Coordinate {name!r} is along more than one acquisition dimension "
                    f"({first_dims[1]!r} and {coord.dims[1]!r}). Only one gettable "
                    "can carry the tags, so tag the values of only one gettable."
                )


def _check_gettables_return_datasets(acquisitions: list[Any]) -> None:
    """Raise a TypeError for the first gettable that did not return a dataset."""
    for position, acquisition in enumerate(acquisitions, start=1):
        if not isinstance(acquisition, xr.Dataset):
            raise TypeError(
                f"Gettable {position} returned {type(acquisition).__name__} instead "
                "of an xarray.Dataset. With return_dataset_v2=True every gettable has "
                "to return its acquisition as an xarray.Dataset, for example a "
                "ScheduleGettable that was made with return_xarray=True."
            )


def _check_number_of_points(
    points: xr.Dataset, n_points: int, *, batched: bool, group_by_tags: bool
) -> None:
    """Raise a ValueError if the points do not hold ``n_points`` points.

    The points of a batch hold ``n_points`` points along ``mc_point``, the first
    dimension of every channel, also when they are grouped by their tags. With
    ``group_by_tags`` the error asks for tags, as a batch of another size can only be
    written when it is tagged.
    """
    if not batched:
        if n_points != 1:
            raise ValueError(
                f"An iterative acquisition holds one point, but n_points is {n_points}."
            )
        return
    for name, channel in points.data_vars.items():
        if channel.shape[0] != n_points:
            raise _wrong_number_of_values(
                name, channel.shape[0], n_points, ask_for_tags=group_by_tags
            )


def _wrong_number_of_values(
    name: Hashable, size: int, n_points: int, *, ask_for_tags: bool
) -> ValueError:
    """Make the error for a batched channel that has the wrong number of values."""
    message = (
        f"Channel {str(name)!r} has {size} values, but the batch has {n_points} points."
    )
    if ask_for_tags:
        message += f" {_TAG_HINT}"
    return ValueError(message)


def _warn_if_coordinates_cannot_be_stored(
    dataset: xr.Dataset, points: xr.Dataset
) -> None:
    """Warn about coordinates of the points that the dataset does not store.

    A coordinate that the first acquisition did not have has no place in the dataset.
    The index of a dimension and a text label are stored once, so another value of
    them cannot be stored.
    """
    new = sorted(str(name) for name in points.coords if name not in dataset.coords)
    changed = sorted(
        str(name)
        for name, coord in points.coords.items()
        if name in dataset.coords and _differs_from_stored_once(coord, dataset[name])
    )
    if new:
        warnings.warn(
            f"The coordinates {new} of this acquisition are not stored, because the "
            "first acquisition did not have them.",
            UserWarning,
            stacklevel=3,  # The caller of write_acquisition_v2
        )
    if changed:
        warnings.warn(
            f"The coordinates {changed} of this acquisition differ from the ones "
            "stored with the first acquisition. Only the first ones are kept, so for "
            "this and later points they do not describe the data.",
            UserWarning,
            stacklevel=3,  # The caller of write_acquisition_v2
        )


def _differs_from_stored_once(coord: xr.DataArray, stored: xr.DataArray) -> bool:
    """Tell if a coordinate that is stored once has another value in the points."""
    if coord.dims == (coord.name,):
        return not stored.variable.equals(coord.variable)
    if _is_label(coord) and _is_label(stored):
        # Every point of the batch must have the stored label.
        return not bool(np.all(coord.values == stored.values))
    return False


def _check_coordinates_match(dataset: xr.Dataset, points: xr.Dataset) -> None:
    """Raise a ValueError if a coordinate does not fit the dataset's coordinates."""
    for name, coord in points.coords.items():
        if name not in dataset.coords:
            continue
        if "batched" in dataset[name].attrs:
            # Only the settables have this attribute, see initialize_dataset_v2.
            raise ValueError(
                f"Coordinate {name!r} of this acquisition has the name of a settable "
                "of the dataset. Rename it in the acquisition."
            )
        if coord.dims == (name,):
            continue
        if _is_label(coord) != _is_label(dataset[name]):
            raise ValueError(
                f"Coordinate {name!r} is {_text_or_not(coord)} in this acquisition, "
                f"but {_text_or_not(dataset[name])} in the dataset."
            )
        incoming = _dimensions_after_mc_point(coord)
        # A label is stored once, so its dimensions do not start with mc_point.
        stored = (
            dict(zip(dataset[name].dims, dataset[name].shape, strict=True))
            if _is_label(dataset[name])
            else _dimensions_after_mc_point(dataset[name])
        )
        # Compared as lists, because the order of the dimensions matters.
        if list(incoming.items()) != list(stored.items()):
            raise ValueError(
                f"Coordinate {name!r} has the dimensions {incoming} in this "
                f"acquisition, but {stored} in the dataset."
            )


def _text_or_not(coord: xr.DataArray) -> str:
    return "text" if _is_label(coord) else "not text"


def _check_points_fit(dataset: xr.Dataset, first_point: int, n_points: int) -> None:
    """Raise a ValueError if the points are not inside the sweep of the dataset."""
    size = _sweep_length(dataset)
    if n_points < 1 or first_point < 0 or first_point + n_points > size:
        raise ValueError(
            f"{n_points} point(s) from point {first_point} do not fit in a dataset "
            f"with {size} points."
        )


def _check_points_match_channels(dataset: xr.Dataset, points: xr.Dataset) -> None:
    """Raise a ValueError if the points do not have the channels of the dataset."""
    stored, incoming = list(dataset.data_vars), list(points.data_vars)
    if set(stored) != set(incoming):
        raise ValueError(
            f"The channels of this acquisition, {sorted(incoming, key=str)}, differ "
            f"from the channels of the dataset, {sorted(stored, key=str)}."
        )
    for name in stored:
        stored_dims = _dimensions_after_mc_point(dataset[name])
        incoming_dims = _dimensions_after_mc_point(points[name])
        # Compared as lists, because the order of the dimensions matters.
        if list(stored_dims.items()) != list(incoming_dims.items()):
            message = (
                f"Channel {name!r} has the dimensions {incoming_dims} in this "
                f"acquisition, but {stored_dims} in the dataset."
            )
            differing = _differing_dimension_names(stored_dims, incoming_dims)
            if any(str(dim).startswith("acq_index_") for dim in differing):
                message += (
                    " Points with different numbers of acquisitions are not "
                    "supported yet."
                )
            raise ValueError(message)
        if points[name].dtype.kind == "c" and dataset[name].dtype.kind != "c":
            raise ValueError(
                f"Channel {name!r} has complex values in this acquisition, but real "
                "values in the dataset, so the imaginary part would be lost."
            )


def _dimensions_after_mc_point(channel: xr.DataArray) -> dict[Hashable, int]:
    """Give the dimensions of a channel after mc_point, in order, with their sizes."""
    return dict(zip(channel.dims[1:], channel.shape[1:], strict=True))


def _differing_dimension_names(
    stored_dims: dict[Hashable, int], incoming_dims: dict[Hashable, int]
) -> set[Hashable]:
    """Give the names of the dimensions that are missing on a side or differ in size."""
    differing = set(stored_dims.items()) ^ set(incoming_dims.items())
    return {dim for dim, _ in differing}


def _soft_average(old: np.ndarray, new: np.ndarray, loop_count: int) -> np.ndarray:
    """Average new values into the old ones, where the old ones are not NaN."""
    if loop_count == 0:
        return new
    averaged = (new + old * loop_count) / (loop_count + 1)
    return np.where(np.isnan(old), new, averaged)


def concat_dataset(
    tuids: list[TUID],
    dim: str | None = "dim_0",
    name: str | None = None,
    analysis_name: str | None = None,
) -> xr.Dataset:
    """Takes in a list of TUIDs and concatenates the corresponding
    datasets. It adds the TUIDs as a coordinate in the new dataset.

    By default, we will extract the unprocessed dataset from each directory, but if
    analysis_name is specified, we will extract the processed dataset for that
    analysis.

    Parameters
    ----------
    tuids:
        List of TUIDs.
    dim:
        Dimension along which to concatenate the datasets.
    analysis_name:
        In the case that we want to extract the processed dataset for give
        analysis, this is the name of the analysis.
    name:
        The name of the concatenated dataset. If None, use the name of the
        first dataset in the list.

    Returns
    -------
    :
        Concatenated dataset with new TUID and references to the old TUIDs.

    """
    if not isinstance(tuids, list):
        raise TypeError(f"type(tuids)={type(tuids)} should be a list of TUIDs")

    dataset_list = []
    extended_tuids = []
    # loop over the TUIDs to get all dataset. Reversed so the extended tuid list can
    # be made
    for i, tuid in enumerate(tuids):
        if analysis_name:
            dataset = load_processed_dataset(tuid, analysis_name=analysis_name)
        else:
            dataset = load_dataset(tuid)
        # Ensure dataset names are consistent
        if i == 0 and not name:
            name = dataset.attrs.get("name")
        dataset.attrs["name"] = name

        # Set dataset attribute 'tuid' to None to resolve conflicting tuids between
        # the loaded datasets
        dataset.attrs["tuid"] = None
        dataset_list.append(dataset)
        extended_tuids += [TUID.datetime(tuid)] * len(dataset[dim])

    new_dataset = xr.concat(dataset_list, dim=dim, combine_attrs="no_conflicts")
    new_coord = {
        "ref_tuids": (
            dim,
            extended_tuids,
            {
                "is_main_coord": True,
                "long_name": "reference_tuids",
                "is_dataset_ref": True,
                "uniformly_spaced": False,
            },
        ),
    }
    new_dataset = new_dataset.assign_coords(new_coord)
    new_dataset.attrs["tuid"] = gen_tuid()
    return new_dataset


def get_varying_parameter_values(
    tuids: list[TUID],
    parameter: str,
) -> np.ndarray:
    """A function that gets a parameter which varies over multiple experiments and puts
    it in a ndarray.

    Parameters
    ----------
    tuids:
        The list of TUIDs from which to get the varying parameter.
    parameter:
        The name and address of the QCoDeS parameter from which to get the
        value, including the instrument name and all submodules. For example
        :code:`"current_source.module0.dac0.current"`.

    Returns
    -------
    :
        The values of the varying parameter.

    """
    value = []
    if not isinstance(tuids, list):
        TypeError(  # noqa :PLW0133
            f"type(tuids)={type(tuids)} should be a list of TUIDs"
        )

    for tuid in tuids:
        try:
            _tuid = TUID(tuid)
            _snapshot = load_snapshot(_tuid)
            value.append(extract_parameter_from_snapshot(_snapshot, parameter)["value"])
        except FileNotFoundError as fnf_error:
            raise FileNotFoundError(fnf_error) from fnf_error
        except ValueError as vl_error:
            raise ValueError(vl_error) from vl_error
        except KeyError as key_error:
            raise KeyError(
                f"Check the varying parameter you put in.\n {key_error}",
            ) from key_error
    values = np.array(value)

    return values


# pylint: disable=redefined-outer-name
def extract_parameter_from_snapshot(
    snapshot: dict[str, Any],
    parameter: str,
) -> dict[str, Any]:
    """A function which takes a parameter and extracts it from a snapshot,
    including in the case where the parameter is part of a nested submodule
    within a QCoDeS instrument.

    Parameters
    ----------
    snapshot:
        The snapshot
    parameter:
        The full address of the QCoDeS parameter as a string, in the format
        :code:`"instrument.submodule.submodule.parameter"` (an arbitrary
        number of nested submodules is a allowed).

    Returns
    -------
    :
        The dict specifying the parameter properties which was extracted from the
        snapshot

    """
    parameter_address = parameter.split(".")
    if len(parameter_address) < 2:
        raise ValueError(
            "parameter must be a string of the form 'instrument.submodule.parameter'",
        )

    try:
        sub_snapshot = snapshot["instruments"][parameter_address[0]]
        for submodule in parameter_address[1:-1]:
            sub_snapshot = sub_snapshot["submodules"][submodule]

        parameter_dict = sub_snapshot["parameters"][parameter_address[-1]]
    except KeyError as key_error:
        raise KeyError(
            f"Parameter {parameter} not found in snapshot. {key_error} not found.",
        ) from key_error

    # Only copy the (small) parameter dict instead of the full snapshot, so that
    # modifying the result does not modify the snapshot
    return deepcopy(parameter_dict)


# pylint: disable=too-many-arguments
def multi_experiment_data_extractor(
    experiment: str,
    parameter: str,
    *,
    new_name: str | None = None,
    t_start: str | None = None,
    t_stop: str | None = None,
    analysis_name: str | None = None,
    dimension: str | None = "dim_0",
) -> xr.Dataset:
    """A data extraction function which loops through multiple quantify data directories
    and extracts the selected varying parameter value and corresponding datasets, then
    compiles this data into a single dataset for further analysis.

    By default, we will extract the unprocessed dataset from each directory, but if
    analysis_name is specified, we will extract the processed dataset for that
    analysis.

    Parameters
    ----------
    experiment:
        The experiment to be included in the new dataset. For example "Pulsed
        spectroscopy"
    parameter:
        The name and address of the QCoDeS parameter from which to get the
        value, including the instrument name and all submodules. For example
        :code:`"current_source.module0.dac0.current"`.
    new_name:
        The name of the new multifile dataset. If no new name is given, it will
        create a new name as `experiment` vs `instrument`.
    t_start:
        Datetime to search from, inclusive. If a string is specified, it will be
        converted to a datetime object using :obj:`~dateutil.parser.parse`.
        If no value is specified, will use the year 1 as a reference t_start.
    t_stop:
        Datetime to search until, exclusive. If a string is specified, it will be
        converted to a datetime object using :obj:`~dateutil.parser.parse`.
        If no value is specified, will use the current time as a reference t_stop.
    analysis_name:
        In the case that we want to extract the processed dataset for give
        analysis, this is the name of the analysis.
    dimension:
        The name of the dataset dimension to concatenate over

    Returns
    -------
    :
        The compiled quantify dataset.

    """
    # Get the tuids of the relevant experiments
    if not isinstance(experiment, str):
        raise TypeError(
            f"experiment variable should be a string. {experiment} is not a string",
        )
    tuids = get_tuids_containing(experiment, t_start=t_start, t_stop=t_stop)
    if new_name is None:
        new_name = f"{experiment} vs {parameter}"

    # Necessary to correctly extend the varying_parameter_values
    tuids.sort()

    # Get the new dataset containing all selected experiments
    new_dataset = concat_dataset(tuids, analysis_name=analysis_name, dim=dimension)

    # Get the varying parameter from the snapshot.json file
    varying_parameter_values = get_varying_parameter_values(tuids, parameter)

    # This counts the number of unique tuids to extend the varying parameter with. This
    # assumes the ref_tuids are sorted.
    _, counts = np.unique(new_dataset.ref_tuids.values, return_counts=True)
    # Extend the varying parameter such that the dimensions line up with the new dataset
    varying_parameter_values_extended = np.repeat(
        varying_parameter_values,
        repeats=counts,
    )
    _snapshot = load_snapshot(tuids[0])
    _parameter_dict = extract_parameter_from_snapshot(_snapshot, parameter)
    # Set the varying parameter as a new coordinate
    nr_existing_coords = len(new_dataset.coords)
    coords = {
        f"x{nr_existing_coords - 1}": (
            "dim_0",
            varying_parameter_values_extended,
            {
                "is_main_coord": True,
                "long_name": _parameter_dict["label"],
                "units": _parameter_dict["unit"],
                "uniformly_spaced": _is_uniformly_spaced_array(
                    varying_parameter_values,
                ),
            },
        ),
    }
    new_dataset = new_dataset.assign_coords(coords)

    # Set new attributes such as name and TUID
    new_attrs = {
        "grid_2d": True,
        "name": f"{new_name}",
        "tuid": f"{gen_tuid()}",
        "xlen": len(new_dataset.dim_0) // len(tuids),
        "ylen": len(tuids),
    }
    new_dataset = new_dataset.assign_attrs(new_attrs)
    return new_dataset


def _to_gridded_fast_2d(
    dataset: xr.Dataset,
    dimension: str,
    coords_names: list[str],
) -> xr.Dataset | None:
    """Fast reshape for regular 2-D rectangular datasets.

    Avoids the pandas MultiIndex overhead of ``set_index`` + ``unstack`` by
    directly reshaping the underlying arrays (~10-15x faster).  Returns
    ``None`` when the grid is not rectangular (caller falls back to the vanilla
    path, which supports NaN-filling for missing points).

    Assumes the quantify convention that ``coords_names[0]`` is the inner
    (fast-varying) coordinate and ``coords_names[1]`` is the outer
    (slow-varying) coordinate, matching :meth:`.MeasurementControl.setpoints_grid`.
    """
    can_use_fast_2d = _can_use_fast_2d(dataset, dimension, coords_names)
    if can_use_fast_2d is None:
        return None

    inner_name, outer_name = coords_names  # x0=inner (fast), x1=outer (slow)

    inner_unique, outer_unique = can_use_fast_2d
    n_inner = len(inner_unique)
    n_outer = len(outer_unique)

    # xarray's unstack orders dimensions alphabetically — match that.
    sorted_dims = sorted(coords_names)
    need_transpose = sorted_dims[0] == inner_name  # inner dim sorts before outer

    new_vars: dict[str, xr.DataArray] = {}
    for var in dataset.data_vars:
        da = dataset[var]
        if dimension in da.dims:
            arr = da.values.reshape(n_outer, n_inner)
            if need_transpose:
                arr = arr.T
            new_vars[str(var)] = xr.DataArray(arr, dims=sorted_dims, attrs=da.attrs)
        else:
            new_vars[str(var)] = da

    uniq = {
        inner_name: inner_unique,
        outer_name: outer_unique,
    }
    return xr.Dataset(
        new_vars,
        coords={dim: uniq[dim] for dim in sorted_dims},
        attrs=dataset.attrs,
    )


def _can_use_fast_2d(
    dataset: xr.Dataset,
    dimension: str,
    coords_names: list[str],
) -> tuple[np.ndarray, np.ndarray] | None:
    """Return the 2-D coordinate axes if dataset is suitable for fast 2-D reshape."""
    if len(coords_names) != 2:
        return None

    inner_name, outer_name = coords_names
    inner_vals = dataset[inner_name].values
    outer_vals = dataset[outer_name].values

    inner_unique = np.unique(inner_vals)
    outer_unique = np.unique(outer_vals)
    n_inner = len(inner_unique)
    n_outer = len(outer_unique)

    # Must be a complete 2-D rectangle.
    if n_inner * n_outer != len(dataset[dimension]):
        return None

    # Must follow setpoints_grid flattening order: inner fast, outer slow.
    if not np.array_equal(inner_vals, np.tile(inner_unique, n_outer)):
        return None
    if not np.array_equal(outer_vals, np.repeat(outer_unique, n_inner)):
        return None

    # Fast path does not preserve extra coordinates that depend on `dimension`.
    if any(
        coord_name not in coords_names and dimension in coord_da.dims
        for coord_name, coord_da in dataset.coords.items()
    ):
        return None

    # Fast path expects variables to be 1-D along `dimension`.
    if any(
        dimension in data_array.dims and len(data_array.dims) != 1
        for data_array in dataset.data_vars.values()
    ):
        return None

    return inner_unique, outer_unique


def to_gridded_dataset(
    quantify_dataset: xr.Dataset,
    dimension: str | None = None,
    coords_names: Any = None,
) -> xr.Dataset:
    """Converts a flattened (a.k.a. "stacked") dataset as the one generated by the
    :func:`~initialize_dataset` to a dataset in which the measured values are mapped
    onto a grid in the `xarray` format.

    This will be meaningful only if the data itself corresponds to a gridded
    measurement.

    Two dataset formats are supported, see :func:`~is_dataset_v2`:

    - A **legacy dataset** is flattened along ``dim_0``. The settables are the
      variables ``x0, x1, ...`` and the measured values are ``y0, y1, ...``.
    - A **dataset v2** is flattened along ``mc_point``. The settables are the
      coordinates ``x0, x1, ...`` and every acquisition channel is a data variable.
      A channel keeps its own dimensions after the grid (for example
      ``acq_index_<channel>`` or the samples of a trace), and its values and
      attributes. Coordinates that have a value per point (for example ``amp`` from
      the schedule) are reshaped onto the grid in the same way.

    .. note::

        Each individual :code:`(x0[i], x1[i], x2[i], ...)` setpoint must be unique.
        For a dataset v2 with more than one grid coordinate, a ``ValueError`` is
        raised if they are not.

    Conversions applied:

    - The names :code:`"x0", "x1", ...` will correspond to the names of the Dimensions.
    - The unique values for each of the :code:`x0, x1, ...` Variables are converted to
        Coordinates.
    - The :code:`y0, y1, ...` Variables (the channels of a dataset v2) are reshaped
        into a (multi-)dimensional grid and associated to the Coordinates.

    .. seealso::

        - :ref:`howto-data-handling-to-gridded`
        - :meth:`.MeasurementControl.setpoints_grid`

    Parameters
    ----------
    quantify_dataset
        Input dataset in the format generated by :func:`~initialize_dataset` or by
        :func:`~initialize_dataset_v2`.
    dimension
        The flattened xarray Dimension of a legacy dataset, by default ``"dim_0"``.
        Not used for a dataset v2, which is always flattened along ``"mc_point"``.
    coords_names
        Optionally specify explicitly which Variables correspond to orthogonal
        coordinates, e.g. datasets holds values for :code:`("x0", "x1")` but only "x0"
        is independent: :code:`to_gridded_dataset(dset, coords_names=["x0"])`.

    Returns
    -------
    :
        The new dataset.

    Raises
    ------
    ValueError
        If the dimension (legacy) or a coordinate is not in the dataset. For a
        dataset v2 also if a coordinate is not a settable along ``mc_point``, if it
        has no settables, or if the setpoints of more than one grid coordinate are
        not unique.

    """
    if is_dataset_v2(quantify_dataset):
        return _to_gridded_dataset_v2(quantify_dataset, coords_names)
    return _to_gridded_dataset_legacy(
        quantify_dataset, "dim_0" if dimension is None else dimension, coords_names
    )


def _to_gridded_dataset_v2(dataset: xr.Dataset, coords_names: Any) -> xr.Dataset:
    """The dataset v2 version of :func:`~to_gridded_dataset`."""
    settables = _settable_names_v2(dataset)
    if coords_names is None:
        coords_names = settables
        if not coords_names:
            raise ValueError(
                f"The dataset v2 has no settables x0, x1, ... along {MC_POINT_DIM!r}."
            )
    else:
        coords_names = list(coords_names)
        for coord in coords_names:
            if coord not in settables:
                raise ValueError(
                    f"Coordinate {coord!r} is not a settable along {MC_POINT_DIM!r}. "
                    f"The settables are {tuple(settables)}."
                )

    # xarray drops the attributes of a coordinate that becomes a dimension, see
    # https://github.com/pydata/xarray/issues/2245, so they are restored at the end.
    attrs_coords = {name: dict(dataset[name].attrs) for name in coords_names}

    gridded = None
    if len(coords_names) == 2:
        # Only used for channels with one value per point and no other coordinates
        # along mc_point, see _can_use_fast_2d.
        gridded = _to_gridded_fast_2d(dataset, MC_POINT_DIM, coords_names)
    if gridded is None:
        if len(coords_names) == 1:
            gridded = dataset.swap_dims({MC_POINT_DIM: coords_names[0]})
        else:
            stacked = dataset.set_index({MC_POINT_DIM: coords_names})
            if not stacked.indexes[MC_POINT_DIM].is_unique:
                raise ValueError(
                    f"The setpoints of {tuple(coords_names)} are not unique, so they "
                    "do not form a grid. Pass fewer coords_names, for example only "
                    "the independent ones."
                )
            gridded = stacked.unstack(MC_POINT_DIM)
    # The grid comes first, in the order of coords_names, then the dimensions that a
    # channel has itself, as with mc_point. unstack puts the new dimensions last, and
    # the fast path sorts them.
    gridded = gridded.transpose(*coords_names, ...)

    for name, attrs in attrs_coords.items():
        gridded[name].attrs = attrs
    if "grid_2d" in gridded.attrs:
        gridded.attrs["grid_2d"] = False
    return gridded


def _settable_names_v2(dataset: xr.Dataset) -> list[str]:
    """Give the settable coordinates x0, x1, ... of a dataset v2, in numerical order."""
    names = [
        str(name)
        for name, coord in dataset.coords.items()
        if isinstance(name, str)
        and name[:1] == "x"
        and name[1:].isdigit()
        and coord.dims == (MC_POINT_DIM,)
    ]
    return sorted(names, key=lambda name: int(name[1:]))


def _to_gridded_dataset_legacy(
    quantify_dataset: xr.Dataset,
    dimension: str,
    coords_names: Any,
) -> xr.Dataset:
    """The legacy dataset version of :func:`~to_gridded_dataset`."""
    if dimension not in (dims := tuple(quantify_dataset.dims)):
        raise ValueError(f"Dimension {dimension} not in dims {dims}.")

    if coords_names is None:
        # for compatibility with older datasets we use `variables` instead of `coords`
        coords_names = sorted(
            v
            for v in quantify_dataset.variables
            if v.startswith("x")  # type: ignore
        )
    else:
        for coord in coords_names:
            vars_ = tuple(quantify_dataset.variables.keys())
            if coord not in vars_:
                raise ValueError(f"Coordinate {coord} not in coordinates {vars_}.")

    # Because xarray in general creates new objects and
    # due to https://github.com/pydata/xarray/issues/2245
    # the attributes need to be saved and restored in the new object
    attrs_coords = tuple(quantify_dataset[name].attrs for name in coords_names)

    # Fast path: for regular 2-D rectangular grids avoid set_coords + set_index
    # + unstack overhead (~10-15x faster).
    if len(coords_names) != 1:
        fast = _to_gridded_fast_2d(quantify_dataset, dimension, list(coords_names))
        if fast is not None:
            for name, attrs in zip(coords_names, attrs_coords):
                fast[name].attrs = attrs
            if "grid_2d" in fast.attrs:
                fast.attrs["grid_2d"] = False
            return fast

    # Convert "xi" variables to Coordinates
    dataset = quantify_dataset.set_coords(coords_names)

    # Convert to a gridded xarray dataset format

    if len(coords_names) == 1:
        # No unstacking needed just swap the dimension
        for var in quantify_dataset.data_vars:
            if dimension in dataset[var].dims:
                dataset.update(
                    {var: dataset[var].swap_dims({dimension: coords_names[0]})},
                )
    else:
        # Make the Dimension `dimension` a MultiIndex(x0, x1, ...)
        dataset = dataset.set_index({dimension: coords_names})
        # See also: https://docs.xarray.dev/en/stable/reshaping.html#stack-and-unstack
        dataset = dataset.unstack(dim=dimension)
    for name, attrs in zip(coords_names, attrs_coords):
        dataset[name].attrs = attrs

    if "grid_2d" in dataset.attrs:
        dataset.attrs["grid_2d"] = False
    return dataset


def find_experiments(
    tuid: TUID | None = None,
    category: str | None = None,
    title: str | None = None,
) -> list[dict[str, Any]]:
    """Find experiments filtered by their metadata.

    Parameters
    ----------
    tuid
        Filter by unique identifier.
    category
        Filter by category of experiment.
    title
        Filter by title of experiment.

    Returns
    -------
    :
        List of metadata for the experiments matching the filters.

    Raises
    ------
    ValueError
        If no filter is given, or if a ``tuid`` is given together with a
        ``category``/``title`` that its metadata doesn't match.
    FileNotFoundError
        If a ``tuid`` is given but it has no metadata file.

    """

    def metadata_matching_filters(
        metadata: dict[str, Any], category: str | None, title: str | None
    ) -> bool:
        keep = True
        if category and category not in metadata["categories"]:
            keep = False
        if title and title != metadata["title"]:
            keep = False
        return keep

    metadata_list: list[dict[str, Any]] = []
    if tuid is None and category is None and title is None:
        raise ValueError("At least one filter needs to be given!")

    if tuid:
        path = locate_experiment_container(tuid=tuid)
        metadata_path = os.path.join(path, METADATA_FILENAME)
        try:
            metadata = load_json(full_path=Path(metadata_path))
            if not isinstance(metadata, dict):
                raise TypeError(
                    f"Expected metadata to be a dict, got {type(metadata).__name__}"
                )
            if not metadata_matching_filters(metadata, category, title):
                raise ValueError(
                    "TUID matching metadata but does not "
                    f"match category:'{category}' and/or title:'{title}'"
                )
            metadata_list.append(metadata)
            return metadata_list
        except FileNotFoundError:
            raise FileNotFoundError(f"Metadata file does not exists in '{path}'")

    datadir = get_datadir()
    for daydir in os.listdir(datadir):
        for expdir in os.listdir(os.path.join(datadir, daydir)):
            metadata_path = os.path.join(datadir, daydir, expdir, METADATA_FILENAME)
            metadata = load_json_safe(full_path=Path(metadata_path))
            if not metadata or not isinstance(metadata, dict):
                continue
            if metadata_matching_filters(metadata, category, title):
                metadata_list.append(metadata)

    return metadata_list


# ######################################################################


def get_latest_tuid(contains: str = "") -> TUID:
    """Returns the most recent tuid.

    .. tip::

        This function is similar to :func:`~get_tuids_containing` but is preferred if
        one is only interested in the most recent
        :class:`~quantify.data.types.TUID` for performance reasons.

    Parameters
    ----------
    contains
        An optional string contained in the experiment name.

    Returns
    -------
    :
        The latest TUID.

    Raises
    ------
    FileNotFoundError
        No data found.

    """
    # `max_results=1, reverse=True` makes sure the tuid is found efficiently asap
    return get_tuids_containing(contains, max_results=1, reverse=True)[0]


def get_next_tuid(current_tuid: TUID, contains: str = "") -> TUID:
    """Returns the first TUID that was generated after the TUID provided.
    A TUID generated later in the same second as the provided one is skipped.

    Parameters
    ----------
    current_TUID
        TUID to find the subsequent TUID of.
    contains
        An optional string contained in the experiment name.

    Returns
    -------
    :
        The first TUID generated after current TUID.

    Raises
    ------
    FileNotFoundError
        No data found.

    """

    current_tuid_dt = TUID.datetime(current_tuid)
    # get_tuids_containing sets the microseconds down to zero when searching
    current_tuid_dt = current_tuid_dt + datetime.timedelta(seconds=1)

    if current_tuid == get_latest_tuid():
        raise FileNotFoundError("Current TUID is the most recent TUID")

    return get_tuids_containing(contains, t_start=current_tuid_dt, max_results=1)[0]


# pylint: disable=too-many-locals
def get_tuids_containing(
    contains: str = "",
    t_start: datetime.datetime | str | None = None,
    t_stop: datetime.datetime | str | None = None,
    max_results: int = sys.maxsize,
    reverse: bool = False,
) -> list[TUID]:
    """Returns a list of tuids containing a specific label.

    .. tip::

        If one is only interested in the most recent
        :class:`~quantify.data.types.TUID`, :func:`~get_latest_tuid` is preferred
        for performance reasons.

    Parameters
    ----------
    contains
        A string contained in the experiment name.
    t_start
        datetime to search from, inclusive. If a string is specified, it will be
        converted to a datetime object using :obj:`~dateutil.parser.parse`.
        If no value is specified, will use the year 1 as a reference t_start.
    t_stop
        datetime to search until, exclusive. If a string is specified, it will be
        converted to a datetime object using :obj:`~dateutil.parser.parse`.
        If no value is specified, will use the current time as a reference t_stop.
    max_results
        Maximum number of results to return. Defaults to unlimited.
    reverse
        If False, sorts tuids chronologically, if True sorts by most recent.

    Returns
    -------
    list
        A list of :class:`~quantify.data.types.TUID`: objects.

    Raises
    ------
    FileNotFoundError
        No data found.

    """
    datadir = get_datadir()
    if isinstance(t_start, str):
        t_start = parse(t_start)
    elif t_start is None:
        t_start = datetime.datetime(1, 1, 1)
    if isinstance(t_stop, str):
        t_stop = parse(t_stop)
    elif t_stop is None:
        t_stop = datetime.datetime.now()

    # date range filters, define here to make the next line more readable
    d_start = t_start.strftime("%Y%m%d")
    d_stop = t_stop.strftime("%Y%m%d")

    def lower_bound(dir_name: str) -> bool:
        return dir_name >= d_start if d_start else True

    def upper_bound(dir_name: str) -> bool:
        return dir_name <= d_stop if d_stop else True

    daydirs = list(
        filter(
            lambda x: x.isdigit() and len(x) == 8 and lower_bound(x) and upper_bound(x),
            os.listdir(datadir),
        ),
    )
    daydirs.sort(reverse=reverse)
    if len(daydirs) == 0:
        err_msg = f"There are no valid day directories in the data folder '{datadir}'"
        if t_start or t_stop:
            err_msg += f", for the range {t_start or ''} to {t_stop or ''}"
        raise FileNotFoundError(err_msg)

    tuids = []
    for daydir in daydirs:
        expdirs = list(
            filter(
                lambda x: (
                    len(x) > 25
                    and (contains in x)  # label is part of exp_name
                    and TUID.is_valid(x[:26])  # tuid is valid
                    and t_start.replace(microsecond=0)
                    <= TUID.datetime_seconds(x)
                    < t_stop
                ),
                os.listdir(os.path.join(datadir, daydir)),
            ),
        )
        expdirs.sort(reverse=reverse)
        for expname in expdirs:
            # Check for inconsistent folder structure for datasets portability
            if daydir != expname[:8]:
                raise FileNotFoundError(
                    f"Experiment container '{expname}' is in wrong day directory "
                    f"'{daydir}'",
                )
            tuids.append(expname[:26])
            if len(tuids) == max_results:
                return tuids
    if len(tuids) == 0:
        raise FileNotFoundError(f"No experiment found containing '{contains}'")
    return tuids


def snapshot(update: bool = False, clean: bool = True) -> dict:
    """State of all instruments setup as a JSON-compatible dictionary (everything
    that the custom JSON encoder class :class:`~qcodes.utils.NumpyJSONEncoder`
    supports).

    Parameters
    ----------
    update
        If True, first gets all values before filling the snapshot.
    clean
        If True, removes certain keys from the snapshot to create a more
        readable and compact snapshot.

    """
    snap = {"instruments": {}, "parameters": {}}

    # Instances of Instrument subclasses are recorded inside their subclasses
    for instrument_class in get_subclasses(Instrument, include_base=True):
        for instrument in (
            instrument_class.instances()
        ):  # qcodes.Instrument.instances() returns valid objects only
            snap["instruments"][instrument.name] = instrument.snapshot(update=update)

    if clean:
        exclude_keys = {
            "inter_delay",
            "post_delay",
            "vals",
            "instrument",
            "functions",
            "__class__",
            "raw_value",
            "instrument_name",
            "full_name",
            "val_mapping",
        }
        snap = delete_keys_from_dict(snap, exclude_keys)

    return snap


# ######################################################################
# Private utilities
# ######################################################################


def _xi_and_yi_match(dsets: Iterable) -> bool:
    """Checks if all xi and yi data variables in `dsets` match.

    Returns `True` only when all these conditions are met:

    - Same number of xi's
    - Same number of yi's
    - Same attributes for xi's across `dsets`
    - Same attributes for yi's across `dsets`
    - Same order of the xi's across `dsets`
    - Same order of the yi's across `dsets`

    Otherwise returns `False`.
    """
    return _vars_match(dsets, var_type="x") and _vars_match(dsets, var_type="y")


def _vars_match(dsets: Iterable, var_type: str = "x") -> bool:
    """Checks if all the datasets have matching xi or yi."""

    def get_xi_attrs(dset: xr.Dataset) -> tuple[dict[str, Any], ...]:
        # Hash is used in order to ensure everything matches:
        # name, long_name, unit, number of xi
        return tuple(dset[xi].attrs for xi in _get_parnames(dset, var_type))

    iterator = map(get_xi_attrs, dsets)
    # We can compare to the first one always
    tup0 = next(iterator, None)

    return all(tup == tup0 for tup in iterator)


def _get_parnames(dset: xr.Dataset, par_type: str) -> Iterable:
    attr = "coords" if par_type == "x" else "data_vars"
    return sorted(key for key in getattr(dset, attr) if key.startswith(par_type))


def _is_batched(obj: Settable | Gettable) -> bool:
    """N.B. This function cannot be imported from quantify.measurement.type due to
    some circular dependencies that it would create in the
    quantify.measurement.__init__.

    Parameters
    ----------
    obj : Settable or Gettable
        settable or gettable to be checked.

    Returns
    -------
    :
        The `.batched` attribute of the settable/gettable `obj`, `False` if not present.

    """
    return getattr(obj, "batched", False)


def _is_uniformly_spaced_array(
    points: np.ndarray,
    rel_tolerance: float = 0.001,
) -> bool:
    """Determines if the points in the array are spaced uniformly.
    Intended mainly for `plotmon` to detect if it needs to interpolate the data first,
    otherwise `pyqtgraph` cannot handle the non-uniform case.

    Usually the points have been generated with `numpy.linspace()` or `numpy.arange`.

    This function is intended to be detect cases such as adaptively sampled datasets,
    logspace, etc..

    Parameters
    ----------
    points
        A 1-dimensional array of points (usually the setpoints in an experiment).
    rel_tolerance
        Maximum relative tolerance with respect to the size of a segment that would be
        generated by a :code:`numpy.linspace(min(points), max(points), len(points) - 1).
        The function returns :code:`False` if any segment in `points` violates this
        tolerance.

    Returns
    -------
    :
        Whether the array is uniformly spaced and monotonously increasing or decreasing.

    Examples
    --------
    This function assumes unique values. This means that if there are duplicates in
    `points` this function will return `False`. E.g.,

    >>> import quantify.data.handling as dh
    ...
    ... dh._is_uniformly_spaced_array([1, 2, 2, 3, 4])
    False

    Additionally, assumes monotonously increasing or decreasing values.

    """
    points = np.asarray(points)
    assert len(np.shape(points)) == 1, "Points must be 1-dimensional."

    # at least 3 points required
    if len(points) <= 2:
        return True

    max_, min_ = np.max(points), np.min(points)
    abs_tolerance = (max_ - min_) / (len(points) - 1) * rel_tolerance

    # Very likely by looking at the first and last segment we already know if it
    # is not uniform and the check is cheap to evaluate
    first_segment = np.abs(points[1] - points[0])
    last_segment = np.abs(points[-2] - points[-1])
    diff_first_last = np.abs(last_segment - first_segment)
    if diff_first_last > abs_tolerance:
        return False

    linspace = np.linspace(points[0], points[-1], len(points))
    diff_square = np.square(linspace[1:-1] - points[1:-1])
    if np.any(diff_square > np.square(abs_tolerance)):  # noqa: SIM103
        return False

    return True


def _instrument_submodules_settable(
    settable: Settable,
) -> list[ParameterBase | InstrumentBase | Settable]:
    """
    Returns a list containing the root instrument, submodules and settable (typically a
    :class:`Parameter`).

    For example, when passing :code:`current_source.module1.output3`, this function will
    return :code:`[current_source, module1, output3]`.

    Parameters
    ----------
    settable
        The settable for which to get the instrument and ancestors.

    Returns
    -------
    :
        A list with the root instrument, all submodules and the settable.

    """

    def _recursive_add_submodules(
        modules: list,
        root: InstrumentBase | InstrumentModule | ChannelTuple,
        parameter: ParameterBase | Settable,
    ) -> bool:
        # Special case for ChannelTuples
        if isinstance(root, ChannelTuple):
            for channel in root:
                in_channel = _recursive_add_submodules(
                    modules=modules, root=channel, parameter=parameter
                )
                if in_channel:
                    modules.append(root)
                    return True
            return False

        # InstrumentBase and InstrumentModule behave similarly
        if parameter in root.parameters.values():
            modules.append(root)
            return True
        if len(root.submodules) == 0:
            return False
        for submodule in root.submodules.values():
            in_submodule = _recursive_add_submodules(
                modules=modules, root=submodule, parameter=parameter
            )
            if in_submodule:
                modules.append(root)
                return True
        return False

    # if not isinstance(settable, (ParameterBase, InstrumentBase, DummyBatchedSettable)):  # noqa: E501
    #     raise TypeError(
    #         f"settable must of type ParameterBase or InstrumentBase but is "
    #         f"{type(settable)}"
    #     )
    try:
        root = settable.root_instrument  # type: ignore
    except AttributeError:
        root = None

    if root is None:
        return [settable]

    modules_list = []
    _recursive_add_submodules(modules_list, root, settable)
    # Since the recursive function adds the last submodule first to the list, we insert
    # the settable at place zero and return the reversed list.
    modules_list.insert(0, settable)
    return modules_list[::-1]


def _generate_long_name(settable: Settable) -> str:
    """
    Generate the :code:`long_name` entry for a dataset coordinate for a settable.

    The long name is based on the label of root instrument and all relevant submodules
    leading to the settable, including the settable. If no label is specified, the
    :code:`name` attribute is used.
    """
    path = _instrument_submodules_settable(settable)
    sublabels = []
    for x in path:
        if hasattr(x, "label"):
            sublabels.append(x.label)  # type: ignore
        elif hasattr(x, "short_name"):
            sublabels.append(x.short_name)  # type: ignore
        else:
            sublabels.append(x.name)  # type: ignore
    return " ".join(sublabels)


def _generate_name(settable: Settable) -> str:
    """
    Generate the :code:`name` entry for a dataset coordinate for a settable.

    The long name is based on the :code:`name` of root instrument and all relevant
    submodules leading to the settable, including the settable.
    """
    path = _instrument_submodules_settable(settable)
    subnames = []
    for x in path:
        # if not isinstance(x, (ParameterBase, InstrumentBase)):
        #     raise TypeError(
        #         f"x must of type ParameterBase or InstrumentBase but is "
        #         f"{type(settable)}"
        #     )
        if hasattr(x, "short_name"):
            subnames.append(x.short_name)  # type: ignore
        else:
            x_name = x.name  # type: ignore
            for preceding_name in subnames:
                x_name = x_name.replace(preceding_name + "_", "")
            subnames.append(x_name)

    return ".".join(subnames)
