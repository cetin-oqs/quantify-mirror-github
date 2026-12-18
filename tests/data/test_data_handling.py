# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
from copy import deepcopy
from datetime import datetime, timedelta
import gc
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import warnings

import dateutil
import numpy as np
import pytest
from qcodes import Instrument, InstrumentChannel, ManualParameter
from qcodes.utils import NumpyJSONEncoder
import uncertainties
import xarray as xr

from quantify.analysis.base_analysis import BasicAnalysis
import quantify.data.handling as dh
from quantify.data.handling import _can_use_fast_2d, _to_gridded_fast_2d
from quantify.data.types import TUID
from quantify.measurement.control import MeasurementControl
from tests.fixtures.data import *  # noqa: F403


@pytest.fixture(scope="function", autouse=True)
def close_all_instruments_at_start():
    """
    This fixture closes all instruments at the start of each test to prevent unexpected
    KeyError from qcodes.Instrument, e.g.'Another instrument has the name: q5', that may
    arise when a previous test already created an instance of an Instrument with that
    name.
    """
    Instrument.close_all()


TUID_1D_1PLOT = "20200430-170837-001-315f36"


def test_gen_tuid():
    ts = datetime.now()
    tuid = dh.gen_tuid(ts)

    assert TUID.is_valid(tuid)
    assert isinstance(tuid, str)


def test_initialize_dataset():
    setpar = ManualParameter("x", unit="m", label="X position")
    getpar = ManualParameter("y", unit="V", label="Signal amplitude")
    setable_pars = [setpar]
    setpoints = np.arange(0, 100, 32)
    setpoints = setpoints.reshape((len(setpoints), 1))

    getable_pars = [getpar]
    dataset = dh.initialize_dataset(setable_pars, setpoints, getable_pars)

    assert isinstance(dataset, xr.Dataset)
    assert len(dataset.data_vars) == 1
    assert dataset.attrs.keys() == {"tuid"}
    assert dataset.variables.keys() == {"x0", "y0"}

    x0 = dataset["x0"]
    assert isinstance(x0, xr.DataArray)
    assert x0.attrs["units"] == "m"
    assert x0.attrs["name"] == "x"
    assert x0.attrs["long_name"] == "X position"

    y0 = dataset["y0"]
    assert isinstance(y0, xr.DataArray)
    assert y0.attrs["units"] == "V"
    assert y0.attrs["name"] == "y"
    assert y0.attrs["long_name"] == "Signal amplitude"

    assert set(dataset.coords.keys()) == {"x0"}
    assert set(dataset.dims) == {"dim_0"}


def test_initialize_dataset_2d():
    xpar = ManualParameter("x", unit="m", label="X position")
    ypar = ManualParameter("y", unit="m", label="Y position")
    getpar = ManualParameter("z", unit="V", label="Signal amplitude")
    setable_pars = [xpar, ypar]
    setpoints = np.arange(0, 100, 32)
    setpoints = setpoints.reshape((len(setpoints) // 2, 2))
    getable_pars = [getpar]

    dataset = dh.initialize_dataset(setable_pars, setpoints, getable_pars)

    assert isinstance(dataset, xr.Dataset)
    assert len(dataset.data_vars) == 1
    assert dataset.attrs.keys() == {"tuid"}
    assert set(dataset.variables.keys()) == {"x0", "x1", "y0"}
    assert set(dataset.coords.keys()) == {"x0", "x1"}


def test_set_datadir(tmp_test_data_dir):
    # Test valid directory creation
    new_dir_path = os.path.join(tmp_test_data_dir, "test_datadir")
    dh.set_datadir(new_dir_path)
    assert os.access(new_dir_path, os.W_OK)

    # Test setting to None
    dh.set_datadir(None)
    assert dh.get_datadir() == dh.default_datadir()

    # Test setting invalid type (not a directory)
    with pytest.raises(TypeError):
        dh.set_datadir(5)

    # Test setting to empty str
    with pytest.raises(FileNotFoundError):
        dh.set_datadir("")


def test_get_datadir(tmp_test_data_dir):
    dh._datadir = None

    with pytest.raises(NotADirectoryError):
        # Ensure users are forced to pick a datadir in order to avoid
        # potential dataloss
        dh.get_datadir()

    new_dir_path = os.path.join(tmp_test_data_dir, "test_datadir2")
    os.mkdir(new_dir_path)
    dh.set_datadir(new_dir_path)
    assert os.path.split(dh.get_datadir())[-1] == "test_datadir2"


def test_default_datadir_env_var(tmp_test_data_dir):
    # Test QUANTIFY_DATADIR environment variable
    env_dir = os.path.join(tmp_test_data_dir, "env_datadir")
    os.makedirs(env_dir, exist_ok=True)

    # Set env var
    original_env = os.environ.get("QUANTIFY_DATADIR")
    os.environ["QUANTIFY_DATADIR"] = env_dir

    try:
        # default_datadir should use env var
        result = dh.default_datadir(verbose=False)
        assert result == Path(env_dir).resolve()
    finally:
        # Restore original env var
        if original_env is None:
            os.environ.pop("QUANTIFY_DATADIR", None)
        else:
            os.environ["QUANTIFY_DATADIR"] = original_env


def test_default_datadir_env_var_expands_user(tmp_test_data_dir, monkeypatch):
    fake_home = tmp_test_data_dir / "fake_home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("QUANTIFY_DATADIR", "~/env_datadir")

    result = dh.default_datadir(verbose=False)
    assert result == (fake_home / "env_datadir").resolve()


def test_set_datadir_expands_user(tmp_test_data_dir, monkeypatch):
    fake_home = tmp_test_data_dir / "fake_home_set_datadir"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))

    dh.set_datadir("~/test_datadir")
    assert Path(dh.get_datadir()) == (fake_home / "test_datadir").resolve()


def test_load_dataset(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = "20200430-170837-001-315f36"
    dataset = dh.load_dataset(tuid=tuid)
    assert dataset.attrs["tuid"] == tuid

    tuid_short = "20200430-170837"
    dataset = dh.load_dataset(tuid=tuid_short)
    assert dataset.attrs["tuid"] == tuid

    with pytest.raises(FileNotFoundError):
        tuid = "20200430-170837-001-3b5f36"
        dh.load_dataset(tuid=tuid)

    with pytest.raises(FileNotFoundError):
        tuid = "20200230-001-170837"
        dh.load_dataset(tuid=tuid)


def test_get_latest_tuid_empty_datadir(tmp_test_data_dir):
    valid_dir_but_no_data = tmp_test_data_dir / "empty"
    dh.set_datadir(valid_dir_but_no_data)
    with pytest.raises(FileNotFoundError) as excinfo:
        dh.get_latest_tuid()
    assert "There are no valid day directories" in str(excinfo.value)


def test_get_latest_tuid_no_match(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    with pytest.raises(FileNotFoundError) as excinfo:
        dh.get_latest_tuid(contains="nonexisting_label")
    assert "No experiment found containing" in str(excinfo.value)


def test_get_latest_tuid_correct_tuid(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = dh.get_latest_tuid(contains="36-Cosine")
    exp_tuid = "20200430-170837-001-315f36"
    assert tuid == exp_tuid


def test_get_next_tuid(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = dh.get_next_tuid("20200430-170837-001-315f36-Cosine test")
    exp_tuid = "20200504-191556-002-4209ee"
    assert tuid == exp_tuid

    tuid = dh.get_next_tuid(
        "20210227-172939-723-53d82c-Resonator_power_id6_4.612GHz", contains="AllXY"
    )
    exp_tuid = "20210331-133734-718-aa9c83"
    assert tuid == exp_tuid

    tuid = dh.get_next_tuid("20230308-235659-059-cf471e-ResonatorFluxSpectroscopy")
    exp_tuid = "20230309-235228-129-1a58f5"
    assert tuid == exp_tuid

    with pytest.raises(FileNotFoundError) as excinfo:
        tuid = dh.get_next_tuid(dh.get_latest_tuid())
    assert "Current TUID is the most recent TUID" in str(excinfo.value)


def test_get_tuids_containing(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuids = dh.get_tuids_containing("Cosine test")
    assert len(tuids) == 2
    assert tuids[0] == "20200430-170837-001-315f36"
    assert tuids[1] == "20200504-191556-002-4209ee"


def test_get_tuids_containing_between_strings(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    t_start = "20201124"
    t_stop = "20201125"

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop)
    assert tuids == [
        "20201124-184709-137-8a5112",
        "20201124-184716-237-918bee",
        "20201124-184722-988-0463d4",
        "20201124-184729-618-85970f",
        "20201124-184736-341-3628d4",
    ]

    t_start = "20201124-180000"
    t_stop = "20201124-190000"

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop)
    assert tuids == [
        "20201124-184709-137-8a5112",
        "20201124-184716-237-918bee",
        "20201124-184722-988-0463d4",
        "20201124-184729-618-85970f",
        "20201124-184736-341-3628d4",
    ]

    t_start = "20201124-18:00:00"
    t_stop = "20201124-18:47:30"

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop)
    assert tuids == [
        "20201124-184709-137-8a5112",
        "20201124-184716-237-918bee",
        "20201124-184722-988-0463d4",
        "20201124-184729-618-85970f",
    ]

    t_start = "2020/11/24 18:00:00"
    t_stop = "2020/11/24 18:47:30"

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop)
    assert tuids == [
        "20201124-184709-137-8a5112",
        "20201124-184716-237-918bee",
        "20201124-184722-988-0463d4",
        "20201124-184729-618-85970f",
    ]

    t_start = "20201124-180000"
    t_stop = "20201124-184725"

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop)
    assert tuids == [
        "20201124-184709-137-8a5112",
        "20201124-184716-237-918bee",
        "20201124-184722-988-0463d4",
    ]


def test_get_tuids_containing_between_exclusive_t_stop(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    t_start = "20201124-180000"
    t_stop = "20201124-184722"  # test if t_stop is inclusive

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop)
    assert tuids == [
        "20201124-184709-137-8a5112",
        "20201124-184716-237-918bee",
    ]


def test_get_tuids_containing_between_inclusive_t_start(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    t_start = "20201124-184709"  # test if t_stop is inclusive
    t_stop = "20201124-184723"

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop)
    assert tuids == [
        "20201124-184709-137-8a5112",
        "20201124-184716-237-918bee",
        "20201124-184722-988-0463d4",
    ]


def test_get_tuids_containing_reverse(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    t_start = "20200814"
    t_stop = "20201124-190000"

    tuids = dh.get_tuids_containing("", t_start=t_start, t_stop=t_stop, reverse=True)
    assert tuids == [
        "20201124-184736-341-3628d4",
        "20201124-184729-618-85970f",
        "20201124-184722-988-0463d4",
        "20201124-184716-237-918bee",
        "20201124-184709-137-8a5112",
        "20200814-134652-492-fbf254",
    ]


def test_get_tuids_containing_between_datetimes(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    t_start = "20200430-170836"
    t_stop = "20200504-200000"
    t_start = dateutil.parser.parse(t_start)
    t_stop = dateutil.parser.parse(t_stop)

    tuids = dh.get_tuids_containing("Cosine test", t_start=t_start, t_stop=t_stop)
    assert tuids[0] == "20200430-170837-001-315f36"
    assert tuids[1] == "20200504-191556-002-4209ee"


def test_get_tuids_containing_subsecond_t_start_t_stop(tmp_test_data_dir):

    dh.set_datadir(tmp_test_data_dir)
    tuid = dh.gen_tuid()
    dh.create_exp_folder(tuid=tuid, name="Dummy experiment")

    tuids = dh.get_tuids_containing(
        "Dummy experiment",
        t_start=TUID.datetime(tuid) - timedelta(milliseconds=10),
    )
    assert tuid in tuids[0]

    tuids = dh.get_tuids_containing(
        "Dummy experiment",
        t_start=TUID.datetime(tuid),
    )
    assert tuid in tuids[0]

    tuids = dh.get_tuids_containing(
        "Dummy experiment",
        t_stop=TUID.datetime(tuid) + timedelta(milliseconds=10),
    )
    assert tuid in tuids[0]


def test_get_tuids_containing_options(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuids = dh.get_tuids_containing("Cosine test", t_start="20200501")
    assert len(tuids) == 1
    assert tuids[0] == "20200504-191556-002-4209ee"

    tuids = dh.get_tuids_containing("Cosine test", t_stop="20200501")
    assert len(tuids) == 1
    assert tuids[0] == "20200430-170837-001-315f36"

    tuids = dh.get_tuids_containing("Cosine test", t_start="20200430")
    assert tuids == ["20200430-170837-001-315f36", "20200504-191556-002-4209ee"]

    tuids = dh.get_tuids_containing(
        "Cosine test", t_start="20200430", t_stop="20200504"
    )
    assert len(tuids) == 1
    assert tuids[0] == "20200430-170837-001-315f36"


def test_get_tuids_containing_max_results(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuids = dh.get_tuids_containing(
        "Cosine test",
        t_start="20200430",
        t_stop="20200505",
        max_results=1,
        reverse=True,
    )
    assert len(tuids) == 1
    assert tuids == ["20200504-191556-002-4209ee"]


def test_get_tuids_containing_none_arg(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    for empties in [
        ("20200505", None),
        (None, "20200430"),
        ("20200410", "20200415"),
        ("20200510", "20200520"),
    ]:
        with pytest.raises(FileNotFoundError):
            dh.get_tuids_containing(
                "Cosine test", t_start=empties[0], t_stop=empties[1]
            )


def test_misplaced_exp_container(tmp_test_data_dir):
    """
    Ensures user is warned if a dataset was misplaced
    """
    tmp_data_path = os.path.join(
        tmp_test_data_dir,
        "misplaced_exp_container",
    )
    date = "20201006"
    container = "20201008-191556-002-4209eg-Experiment from my colleague"
    os.makedirs(os.path.join(tmp_data_path, date, container), exist_ok=True)
    dh.set_datadir(tmp_data_path)
    with pytest.raises(FileNotFoundError):
        dh.get_tuids_containing(contains="colleague")

    # cleanup
    shutil.rmtree(tmp_data_path)


def test_locate_experiment_container(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = "20200430-170837-001-315f36"
    experiment_container = dh.locate_experiment_container(tuid=tuid)
    path_parts = Path(experiment_container).parts

    assert tuid in path_parts[-1]
    assert "Cosine test" in path_parts[-1]
    assert path_parts[-2] == "20200430"
    assert path_parts[-3] == os.path.split(tmp_test_data_dir)[-1]


def test_load_dataset_from_path(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = "20200430-170837-001-315f36"
    path = Path(dh.locate_experiment_container(tuid=tuid)) / dh.DATASET_NAME
    dataset = dh.load_dataset_from_path(path)
    assert dataset.attrs["tuid"] == tuid


def test_dh_load_dataset_complex_numbers():
    complex_float = 1.0 + 5.0j
    complex_int = 1 + 4j
    dataset = mk_dataset_complex_array(
        complex_float=complex_float, complex_int=complex_int
    )
    tmp_dir = tempfile.TemporaryDirectory()
    path = Path(tmp_dir.name) / dh.DATASET_NAME
    dataset.to_netcdf(path, engine="h5netcdf", invalid_netcdf=True)

    load_dataset = dh.load_dataset_from_path(path)
    assert load_dataset.y0.values[0] == complex_int
    assert load_dataset.y1.values[0] == complex_float
    tmp_dir.cleanup()


def test_write_quantify_dataset():
    complex_float = 1.0 + 6.0j
    complex_int = 1 + 3j
    dataset = mk_dataset_complex_array(
        complex_float=complex_float, complex_int=complex_int
    )

    tmp_dir = tempfile.TemporaryDirectory()
    path = Path(tmp_dir.name) / dh.DATASET_NAME
    dh.write_dataset(path, dataset)

    load_dataset = xr.load_dataset(path, engine="h5netcdf")
    assert load_dataset.y0.values[0] == complex_int
    assert load_dataset.y1.values[0] == complex_float
    tmp_dir.cleanup()


def test_write_quantify_dataset_np_bool():
    dataset = mk_dataset_complex_array(complex_float=1.0j, complex_int=2.0j)

    dataset.attrs["test_attr"] = np.bool_(True)
    dataset.x0.attrs["test_attr"] = np.bool_(True)
    dataset.y0.attrs["test_attr"] = np.bool_(False)

    tmp_dir = tempfile.TemporaryDirectory()
    path = Path(tmp_dir.name) / dh.DATASET_NAME
    dh.write_dataset(path, dataset)

    load_dataset = xr.load_dataset(path, engine="h5netcdf")

    assert bool(load_dataset.attrs["test_attr"]) is True
    assert bool(load_dataset.x0.attrs["test_attr"]) is True
    assert bool(load_dataset.y0.attrs["test_attr"]) is False

    tmp_dir.cleanup()


def test_snapshot():
    empty_snap = dh.snapshot()
    assert empty_snap == {"instruments": {}, "parameters": {}}
    test_MC = MeasurementControl(name="MC")

    test_MC.update_interval(0.77)

    snap = dh.snapshot()

    assert snap["instruments"].keys() == {"MC"}
    assert snap["instruments"]["MC"]["parameters"]["update_interval"]["value"] == 0.77

    test_MC.close()


def test_snapshot_list(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = "20200430-170837-001-315f36"

    experiment_directory = dh.locate_experiment_container(tuid=tuid)
    snap = dh.snapshot()

    snap["instruments"]["test_instrument"] = {"parameters": {"test_list": [1, 2, 3]}}

    full_path_to_file = f"{experiment_directory}/test_snapshot_list.json"
    with open(full_path_to_file, "w", encoding="utf-8") as file:
        json.dump(snap, file, cls=NumpyJSONEncoder, indent=4)
    decoded_snapshot = dh.load_snapshot(
        tuid=tuid,
        list_to_ndarray=True,
        file="test_snapshot_list.json",
    )
    assert isinstance(
        decoded_snapshot["instruments"]["test_instrument"]["parameters"]["test_list"],
        np.ndarray,
    )


def test_snapshot_dead_instruments():
    """Ensure that the snapshot does not include closed (dead) instruments."""
    instrument_a = Instrument("a")
    instrument_b = Instrument("b")

    # Close 'a' so it becomes a dead instrument and should not appear in the snapshot
    instrument_a.close()
    gc.collect()

    snap = dh.snapshot()

    assert "a" not in snap["instruments"]
    assert set(snap["instruments"].keys()) == {"b"}

    instrument_b.close()


def test_dynamic_dataset():
    x = ManualParameter("x", unit="m", label="X position")
    y = ManualParameter("y", unit="m", label="Y position")
    z = ManualParameter("z", unit="V", label="Signal amplitude")
    settables = [x, y]
    gettables = [z]
    dset = dh.initialize_dataset(settables, np.empty((len(settables), 8)), gettables)

    x0_vals = np.random.random(8)
    x1_vals = np.random.random(8)
    y0_vals = np.random.random(8)
    dset["x0"].values[:] = x0_vals
    dset["x1"].values[:] = x1_vals
    dset["y0"].values[:] = y0_vals

    dset_grown = dh.grow_dataset(dset)
    assert len(dset_grown["x0"]) == len(dset_grown["x1"]) == len(dset_grown["y0"]) == 16
    assert np.isnan(dset_grown["x0"][8:]).all()
    assert np.isnan(dset_grown["x1"][8:]).all()
    assert np.isnan(dset_grown["y0"][8:]).all()
    assert dset_grown.attrs == dset.attrs
    assert dset_grown.x0.attrs == dset.x0.attrs
    assert dset_grown.x1.attrs == dset.x1.attrs
    assert dset_grown.y0.attrs == dset.y0.attrs

    x0_vals_ext = np.random.random(3)
    x1_vals_ext = np.random.random(3)
    y0_vals_ext = np.random.random(3)

    dset_grown["x0"].values[8:11] = x0_vals_ext
    dset_grown["x1"].values[8:11] = x1_vals_ext
    dset_grown["y0"].values[8:11] = y0_vals_ext

    dset_trimmed = dh.trim_dataset(dset_grown)
    assert (
        len(dset_trimmed["x0"])
        == len(dset_trimmed["x1"])
        == len(dset_trimmed["y0"])
        == 11
    )
    np.array_equal(dset_trimmed["x0"], np.concatenate([x0_vals, x0_vals_ext]))
    np.array_equal(dset_trimmed["x1"], np.concatenate([x1_vals, x1_vals_ext]))
    np.array_equal(dset_trimmed["y0"], np.concatenate([y0_vals, y0_vals_ext]))

    assert not np.isnan(dset_trimmed["x0"]).any()
    assert not np.isnan(dset_trimmed["x1"]).any()
    assert not np.isnan(dset_trimmed["y0"]).any()
    assert dset_trimmed.attrs == dset.attrs
    assert dset_trimmed.x0.attrs == dset.x0.attrs
    assert dset_trimmed.x1.attrs == dset.x1.attrs
    assert dset_trimmed.y0.attrs == dset.y0.attrs

    assert "tuid" in dset_trimmed.attrs


# Dataset v2 skeleton: initialize_dataset_v2, add_channels_v2, grow_dataset_v2 and
# trim_dataset_v2. The acquisitions below are small versions of what a gettable
# returns for one point: one variable per acquisition channel, with the attributes
# `acq_protocol` and `acq_index_dim_name`, and dimensions like `acq_index_<channel>`.


class _FakeSettable:
    """The smallest settable that the dataset helpers can read."""

    def __init__(self, name, label, unit, batched, batch_size=None):
        self.name = name
        self.label = label
        self.unit = unit
        self.batched = batched
        if batch_size is not None:
            self.batch_size = batch_size


def _binned_channel(values, dim_name, protocol="SSBIntegrationComplex"):
    return xr.DataArray(
        np.asarray(values),
        dims=[dim_name],
        coords={dim_name: np.arange(len(values))},
        attrs={"acq_protocol": protocol, "acq_index_dim_name": dim_name},
    )


def _trace_channel(n_samples, trace_dim, acq_dim):
    # One acquisition index and a time axis in seconds that does not start at zero.
    return xr.DataArray(
        np.ones((1, n_samples), dtype=complex),
        dims=[acq_dim, trace_dim],
        coords={acq_dim: [0], trace_dim: 2e-9 + np.arange(n_samples) * 1e-9},
        attrs={"acq_protocol": "Trace", "acq_index_dim_name": acq_dim},
    )


def _legacy_settable_attrs(settables, setpoints):
    """The attributes that the legacy initialize_dataset gives to its x variables."""
    gettable = ManualParameter("z", unit="V", label="Signal amplitude")
    legacy = dh.initialize_dataset(settables, setpoints, [gettable])
    return {f"x{i}": legacy[f"x{i}"].attrs for i in range(len(settables))}


def _v2_frame(n_points=3):
    xpar = ManualParameter("x", unit="s", label="Time")
    return dh.initialize_dataset_v2([xpar], [np.arange(n_points, dtype=float)])


def _v2_dataset_with_values(n_points=3):
    """Two settables, a binned channel and a Trace channel, all holding values."""
    xpar = ManualParameter("x", unit="s", label="Time")
    ypar = ManualParameter("y", unit="V", label="Amplitude")
    frame = dh.initialize_dataset_v2(
        [xpar, ypar],
        [np.arange(n_points, dtype=float), 10.0 * np.arange(n_points)],
        experiment_attrs={"name": "demo", "history": ["created"]},
    )
    acquisition = xr.Dataset(
        {
            "q0.ro": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0.ro"),
            1: _trace_channel(4, "trace_index_1", "acq_index_1"),
        },
        coords={"repetition": ("acq_index_q0.ro", [10, 20])},
    )
    dataset = dh.add_channels_v2(frame, acquisition)
    for name in dataset.data_vars:
        shape = dataset[name].shape
        dataset[name].values[...] = (1 + 1j) * np.arange(np.prod(shape)).reshape(shape)
    return dataset


def _assert_no_shared_memory(new, old):
    """Check that no variable of `new` is a view on the memory of `old`.

    The values of a dimension coordinate are read-only, because xarray keeps them in
    an immutable index. Nobody can change them through a shared view, so they are
    skipped. The names of the variables that were compared are returned.
    """
    checked = []
    for name in old.variables:
        old_values = old[name].values
        if not old_values.flags.writeable:
            continue
        assert not np.shares_memory(new[name].values, old_values), name
        checked.append(name)
    return checked


@pytest.mark.parametrize("n_settables", [1, 2])
def test_initialize_dataset_v2_settable_coordinates(n_settables):
    settables = [
        ManualParameter("x", unit="m", label="X position"),
        ManualParameter("y", unit="s", label="Y delay"),
    ][:n_settables]
    setpoints = [np.array([0.0, 1.0, 2.0, 3.0]) * (i + 1) for i in range(n_settables)]

    dataset = dh.initialize_dataset_v2(settables, setpoints)

    assert isinstance(dataset, xr.Dataset)
    assert dict(dataset.sizes) == {"mc_point": 4}
    assert set(dataset.coords) == {f"x{i}" for i in range(n_settables)}
    legacy_attrs = _legacy_settable_attrs(settables, setpoints)
    for i in range(n_settables):
        coordinate = dataset[f"x{i}"]
        assert coordinate.dims == ("mc_point",)
        np.testing.assert_array_equal(coordinate.values, setpoints[i])
        assert coordinate.attrs == legacy_attrs[f"x{i}"]
    assert dataset["x0"].attrs == {
        "name": "x",
        "long_name": "X position",
        "units": "m",
        "batched": False,
    }
    if n_settables == 2:
        assert dataset["x1"].attrs["units"] == "s"
        assert dataset["x1"].attrs["name"] == "y"


def test_initialize_dataset_v2_accepts_one_2d_array_with_a_row_per_settable():
    # This is how the measurement control stores its setpoints: shape (M, N).
    settables = (
        ManualParameter("x", unit="m", label="X position"),
        ManualParameter("y", unit="s", label="Y delay"),
    )
    setpoints = np.array([[0.0, 1.0, 2.0], [10.0, 20.0, 30.0]])

    dataset = dh.initialize_dataset_v2(settables, setpoints)

    assert dict(dataset.sizes) == {"mc_point": 3}
    np.testing.assert_array_equal(dataset["x0"].values, [0.0, 1.0, 2.0])
    np.testing.assert_array_equal(dataset["x1"].values, [10.0, 20.0, 30.0])


def test_initialize_dataset_v2_batched_settable_attrs():
    settables = [
        _FakeSettable("amp", "Amplitude", "V", batched=True, batch_size=16),
        _FakeSettable("freq", "Frequency", "Hz", batched=True),
        _FakeSettable("delay", "Delay", "s", batched=False, batch_size=8),
        ManualParameter("t", unit="s", label="Time"),
    ]
    setpoints = [np.arange(4.0) for _ in settables]

    dataset = dh.initialize_dataset_v2(settables, setpoints)

    assert dataset["x0"].attrs == {
        "name": "amp",
        "long_name": "Amplitude",
        "units": "V",
        "batched": True,
        "batch_size": 16,
    }
    # Batched without a batch size, and not batched with a batch size: no batch_size.
    assert dataset["x1"].attrs["batched"] is True
    assert "batch_size" not in dataset["x1"].attrs
    assert dataset["x2"].attrs["batched"] is False
    assert "batch_size" not in dataset["x2"].attrs
    assert dataset["x3"].attrs["batched"] is False
    legacy_attrs = _legacy_settable_attrs(settables, setpoints)
    for name, attrs in legacy_attrs.items():
        assert dataset[name].attrs == attrs


def test_initialize_dataset_v2_tuid_and_experiment_attrs(monkeypatch):
    setpar = ManualParameter("x", unit="m", label="X position")
    experiment_attrs = {"name": "my_experiment", "grid_2d": False, "xlen": 3}

    dataset = dh.initialize_dataset_v2(
        [setpar], [np.arange(3.0)], experiment_attrs=experiment_attrs
    )

    assert TUID.is_valid(dataset.attrs["tuid"])
    assert dataset.attrs["name"] == "my_experiment"
    assert dataset.attrs["grid_2d"] is False
    assert dataset.attrs["xlen"] == 3
    # The tuid comes first, like in the legacy dataset, then the marker of a dataset
    # v2, and the given attrs are kept.
    assert list(dataset.attrs) == ["tuid", "dataset_v2", "name", "grid_2d", "xlen"]
    assert experiment_attrs == {"name": "my_experiment", "grid_2d": False, "xlen": 3}

    # Without experiment attrs there is only a tuid and the marker.
    plain = dh.initialize_dataset_v2([setpar], [np.arange(3.0)])
    assert plain.attrs.keys() == {"tuid", "dataset_v2"}
    assert plain.attrs["tuid"] != dataset.attrs["tuid"]

    # The tuid comes from gen_tuid, the helper that the legacy function uses.
    fixed_tuid = "20200430-170837-001-315f36"
    monkeypatch.setattr(dh, "gen_tuid", lambda: fixed_tuid)
    assert dh.initialize_dataset_v2([setpar], [np.arange(3.0)]).attrs["tuid"] == (
        fixed_tuid
    )


def test_initialize_dataset_v2_copies_the_experiment_attrs():
    experiment_attrs = {"history": ["created"]}
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="m")],
        [np.arange(3.0)],
        experiment_attrs=experiment_attrs,
    )

    dataset.attrs["history"].append("changed")

    assert experiment_attrs == {"history": ["created"]}


def test_initialize_dataset_v2_has_no_channels_and_no_mc_point_coordinate():
    settables = [
        ManualParameter("x", unit="m", label="X position"),
        ManualParameter("y", unit="s", label="Y delay"),
    ]
    dataset = dh.initialize_dataset_v2(settables, [np.arange(5.0), np.arange(5.0)])

    assert len(dataset.data_vars) == 0
    assert "mc_point" in dataset.sizes
    # Code that treats every coordinate as a settable must only find x0 and x1.
    assert set(dataset.coords) == {"x0", "x1"}
    assert "mc_point" not in dataset.variables
    assert "mc_point" not in dataset.indexes


def test_initialize_dataset_v2_copies_the_setpoints():
    setpoints = np.arange(3.0)

    dataset = dh.initialize_dataset_v2([ManualParameter("x", unit="m")], [setpoints])
    dataset["x0"].values[0] = 99.0
    setpoints[1] = -1.0

    assert setpoints[0] == 0.0
    assert dataset["x0"].values[1] == 1.0


def test_initialize_dataset_v2_without_points():
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="m"), ManualParameter("y", unit="m")],
        [np.zeros(0), np.zeros(0)],
    )

    assert dict(dataset.sizes) == {"mc_point": 0}
    assert dataset["x0"].shape == (0,)
    assert "tuid" in dataset.attrs


@pytest.mark.parametrize(
    ("n_settables", "setpoints", "message"),
    [
        (0, [], "At least one settable"),
        (1, [np.arange(3.0), np.arange(3.0)], "Got 1 settables but 2 setpoint arrays"),
        (2, [np.arange(3.0)], "Got 2 settables but 1 setpoint arrays"),
        (1, [np.zeros((2, 2))], "must be one-dimensional"),
        (1, np.arange(3.0), "must be one-dimensional"),
        (2, [np.arange(3.0), np.arange(4.0)], "same number of points"),
    ],
)
def test_initialize_dataset_v2_rejects_setpoints_that_do_not_fit(
    n_settables, setpoints, message
):
    settables = [ManualParameter(f"p{i}", unit="m") for i in range(n_settables)]

    with pytest.raises(ValueError, match=message):
        dh.initialize_dataset_v2(settables, setpoints)


@pytest.mark.parametrize(
    "key, value",
    [("tuid", "20200430-170837-001-315f36"), ("dataset_v2", False)],
)
def test_initialize_dataset_v2_rejects_its_own_attrs_in_the_experiment_attrs(
    key, value
):
    with pytest.raises(ValueError, match=f"cannot have a '{key}' key"):
        dh.initialize_dataset_v2(
            [ManualParameter("x", unit="m")],
            [np.arange(3.0)],
            experiment_attrs={key: value},
        )


def test_initialize_dataset_v2_marks_the_dataset(tmp_path):
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="m")], [np.arange(3.0)]
    )

    assert dataset.attrs[dh.DATASET_V2_ATTR] is True

    # The marker is saved. It comes back as a numpy boolean.
    path = tmp_path / "dataset_v2.hdf5"
    dh.write_dataset(path, dataset)
    loaded = dh.load_dataset_from_path(path).attrs[dh.DATASET_V2_ATTR]
    assert isinstance(loaded, np.bool_)
    assert loaded


def test_initialize_dataset_v2_marker_stays_on_a_grid():
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="m"), ManualParameter("y", unit="m")],
        [np.tile(np.arange(2.0), 3), np.repeat(np.arange(3.0), 2)],
    )

    gridded = dh.to_gridded_dataset(dataset, dimension="mc_point")

    assert "mc_point" not in gridded.dims
    assert gridded.attrs[dh.DATASET_V2_ATTR] is True


def _v2_dataset_with_a_channel_named_y0():
    """A channel can have any name, also the name of a legacy variable."""
    return dh.write_acquisition_v2(
        _v2_frame(),
        [_one_point_acquisition(1 + 2j, name="y0")],
        first_point=0,
        n_points=1,
        batched=False,
    )


def _gridded_v2_dataset():
    """A dataset v2 on a grid: it has no mc_point any more, only the marker."""
    return dh.to_gridded_dataset(_v2_frame())


@pytest.mark.parametrize(
    "make_dataset",
    [
        _v2_frame,
        _v2_dataset_with_values,
        _v2_dataset_with_a_channel_named_y0,
        _gridded_v2_dataset,
    ],
    ids=["without_channels", "channels", "channel_named_y0", "gridded"],
)
def test_is_dataset_v2_true_for_a_dataset_v2(make_dataset):
    assert dh.is_dataset_v2(make_dataset())


@pytest.mark.parametrize("marker", [True, np.True_, False, np.False_])
def test_is_dataset_v2_follows_the_marker(marker):
    # The marker wins over the dimension; after loading it is a numpy boolean.
    dataset = xr.Dataset(
        {"a": ("dim_0", np.arange(3.0))}, attrs={dh.DATASET_V2_ATTR: marker}
    )

    assert dh.is_dataset_v2(dataset) is bool(marker)


def _legacy_dataset():
    xpar = ManualParameter("x", unit="s")
    ypar = ManualParameter("y", unit="V")
    return dh.initialize_dataset([xpar], [np.arange(3.0)], [ypar])


def _legacy_dataset_without_y_variables():
    return xr.Dataset(
        {"signal": ("dim_0", np.arange(3.0))}, coords={"x0": ("dim_0", np.arange(3.0))}
    )


def _gridded_legacy_dataset():
    return dh.to_gridded_dataset(_legacy_dataset())


@pytest.mark.parametrize(
    "make_dataset",
    [_legacy_dataset, _legacy_dataset_without_y_variables, _gridded_legacy_dataset],
    ids=["legacy", "legacy_without_y_variables", "gridded"],
)
def test_is_dataset_v2_false_for_a_legacy_dataset(make_dataset):
    assert not dh.is_dataset_v2(make_dataset())


_S21_VALUES = np.array([1 + 2j, 3 - 1j, -2 + 0.5j])


def _legacy_s21_dataset(units=("V", "V")):
    """A legacy dataset that holds _S21_VALUES in y0, y1.

    With units ("V", "deg") they are magnitude and phase, otherwise I and Q.
    """
    xpar = ManualParameter("x", unit="s")
    gettables = [ManualParameter(f"y{i}", unit=units[i]) for i in range(2)]
    dataset = dh.initialize_dataset([xpar], [np.arange(3.0)], gettables)
    dataset = dataset.set_coords("x0")
    if units[1] == "deg":
        parts = np.abs(_S21_VALUES), np.angle(_S21_VALUES, deg=True)
    else:
        parts = _S21_VALUES.real, _S21_VALUES.imag
    dataset["y0"].values[:] = parts[0]
    dataset["y1"].values[:] = parts[1]
    return dataset


def _v2_s21_dataset(channels=("0",), protocol="SSBIntegrationComplex"):
    """A dataset v2 whose channel number k holds _S21_VALUES * (k + 1)."""
    dataset = _v2_frame()
    acquisition = xr.Dataset(
        {
            name: _binned_channel(_S21_VALUES * (k + 1), f"acq_index_{name}", protocol)
            for k, name in enumerate(channels)
        }
    )
    return dh.write_acquisition_v2(
        dataset, [acquisition], first_point=0, n_points=3, batched=True
    )


@pytest.mark.parametrize("units", [("V", "V"), ("V", "deg")], ids=["IQ", "mag_phase"])
def test_get_s21_legacy(units):
    dataset = _legacy_s21_dataset(units=units)

    s21 = dh.get_s21(dataset)

    np.testing.assert_allclose(s21.values, _S21_VALUES)
    assert s21.dims == ("mc_point",)
    np.testing.assert_array_equal(s21["x0"].values, [0.0, 1.0, 2.0])
    assert s21.name == "S21"
    assert s21.attrs == {
        "units": "V",
        "name": "S21",
        "long_name": "Transmission $S_{21}$",
    }


def test_get_s21_legacy_gives_x_variables_as_coordinates():
    dataset = _legacy_s21_dataset().reset_coords("x0")
    assert "x0" in dataset.data_vars

    s21 = dh.get_s21(dataset)

    np.testing.assert_array_equal(s21["x0"].values, [0.0, 1.0, 2.0])


def test_get_s21_legacy_with_only_y0():
    xpar, ypar = ManualParameter("x", unit="s"), ManualParameter("p", unit="")
    dataset = dh.initialize_dataset([xpar], [np.arange(3.0)], [ypar])
    dataset["y0"].values[:] = [0.1, 0.5, 0.9]

    s21 = dh.get_s21(dataset)

    np.testing.assert_array_equal(s21.values, [0.1, 0.5, 0.9])
    assert s21.dims == ("mc_point",)


@pytest.mark.parametrize("channel", [1, "0", "q0"])
def test_get_s21_legacy_only_gives_channel_0(channel):
    dataset = _legacy_s21_dataset()

    with pytest.raises(ValueError, match="only gives channel 0"):
        dh.get_s21(dataset, channel=channel)


@pytest.mark.parametrize("channel", [None, 0, "0"])
def test_get_s21_v2(channel):
    dataset = _v2_s21_dataset()

    s21 = dh.get_s21(dataset, channel=channel)

    np.testing.assert_array_equal(s21.values, _S21_VALUES)
    assert s21.dims == ("mc_point",)
    np.testing.assert_array_equal(s21["x0"].values, [0.0, 1.0, 2.0])
    assert s21.name == "S21"
    assert s21.attrs["long_name"] == "Transmission $S_{21}$"
    assert s21.attrs["acq_protocol"] == "SSBIntegrationComplex"
    # The dataset itself is not changed.
    assert dataset["0"].attrs["long_name"] == "Voltage 0"


def test_get_s21_v2_keeps_the_other_dimensions_of_the_channel():
    dataset = _v2_frame()
    for k in range(3):
        acquisition = xr.Dataset({"q0": _binned_channel([k, k + 0.5j], "acq_index_q0")})
        dataset = dh.write_acquisition_v2(
            dataset, [acquisition], first_point=k, n_points=1, batched=False
        )

    s21 = dh.get_s21(dataset)

    assert s21.dims == ("mc_point", "acq_index_q0")
    np.testing.assert_array_equal(s21.values[2], [2, 2 + 0.5j])


def test_get_s21_v2_selects_a_channel_by_name():
    dataset = _v2_s21_dataset(channels=("q0", "q1"))

    np.testing.assert_array_equal(dh.get_s21(dataset, "q1").values, 2 * _S21_VALUES)


@pytest.mark.parametrize(
    "channel, match",
    [(None, "pass the one to use"), ("q2", "Channel 'q2' is not in the dataset")],
)
def test_get_s21_v2_rejects_a_channel_that_is_not_there(channel, match):
    dataset = _v2_s21_dataset(channels=("q0", "q1"))

    with pytest.raises(ValueError, match=match):
        dh.get_s21(dataset, channel=channel)


@pytest.mark.parametrize(
    "protocol",
    [
        "ThresholdedAcquisition",
        "WeightedThresholdedAcquisition",
        "TriggerCount",
        "ThresholdedTriggerCount",
        "DualThresholdedTriggerCount",
        "Timetag",
        "TimetagTrace",
    ],
)
def test_get_s21_v2_rejects_a_channel_that_is_not_a_voltage(protocol):
    dataset = _v2_s21_dataset(protocol=protocol)

    with pytest.raises(ValueError, match="not a voltage"):
        dh.get_s21(dataset)


def test_get_s21_gives_the_same_signal_for_both_formats():
    legacy = dh.get_s21(_legacy_s21_dataset())
    v2 = dh.get_s21(_v2_s21_dataset())

    xr.testing.assert_allclose(legacy, v2)


def _v2_dataset_with_device_elements(device_elements):
    """A dataset v2 with the channels in ``device_elements``, in that order.

    The values are the attributes ``device_elements`` of the channels, ``None`` leaves
    the attribute out.
    """
    dataset = _v2_s21_dataset(channels=tuple(device_elements))
    for channel, elements in device_elements.items():
        if elements is not None:
            dataset[channel].attrs["device_elements"] = elements
    return dataset


def test_channels_of_device_element_in_memory():
    dataset = _v2_dataset_with_device_elements(
        {"0": ["q0"], "1": ["q1"], "2": ["q0", "q1"]}
    )

    assert dh.channels_of_device_element(dataset, "q0") == ["0", "2"]
    assert dh.channels_of_device_element(dataset, "q1") == ["1", "2"]


@pytest.mark.parametrize(
    "stored, device_element, expected",
    [
        ("q0", "q0", ["0"]),
        ("q0", "q1", []),
        (["q0", "q1"], "q1", ["0"]),
        (("q0", "q1"), "q0", ["0"]),
        (np.array([], dtype=float), "q0", []),
        ([], "q0", []),
    ],
    ids=[
        "text_match",
        "text_no_match",
        "list",
        "tuple",
        "empty_array",
        "empty_list",
    ],
)
def test_channels_of_device_element_reads_the_forms_of_the_attribute(
    stored, device_element, expected
):
    dataset = _v2_dataset_with_device_elements({"0": stored})

    assert dh.channels_of_device_element(dataset, device_element) == expected


@pytest.mark.parametrize("stored", ["q10", ["q10"]], ids=["text", "list"])
def test_channels_of_device_element_needs_the_whole_name_to_match(stored):
    dataset = _v2_dataset_with_device_elements({"0": stored, "1": "q1"})

    assert dh.channels_of_device_element(dataset, "q1") == ["1"]
    assert dh.channels_of_device_element(dataset, "q10") == ["0"]
    assert dh.channels_of_device_element(dataset, "Q1") == []


def test_channels_of_device_element_skips_a_channel_without_the_attribute():
    dataset = _v2_dataset_with_device_elements({"0": None, "1": ["q0"]})

    assert dh.channels_of_device_element(dataset, "q0") == ["1"]


def test_channels_of_device_element_keeps_the_order_of_the_dataset():
    dataset = _v2_dataset_with_device_elements({"2": ["q0"], "0": ["q0"], "1": ["q0"]})

    assert dh.channels_of_device_element(dataset, "q0") == ["2", "0", "1"]


def test_channels_of_device_element_gives_the_names_as_they_are():
    # Not only text: the acquisition of the instrument coordinator has integer names.
    acquisition = xr.Dataset(
        {
            0: ("t", [1.0], {"device_elements": ["q0"]}),
            1: ("t", [1.0], {"device_elements": ["q1"]}),
        }
    )

    assert dh.channels_of_device_element(acquisition, "q1") == [1]


def test_channels_of_device_element_after_saving_and_loading(tmp_path):
    dataset = _v2_dataset_with_device_elements(
        {"0": ["q0"], "1": ["q0", "q1"], "2": [], "3": None}
    )
    path = tmp_path / dh.DATASET_NAME
    dh.write_dataset(path, dataset)

    loaded = dh.load_dataset_from_path(path)

    # The forms that the saved attribute takes. If they change, this test must still
    # cover the one item text and the empty array.
    assert loaded["0"].attrs["device_elements"] == "q0"
    assert loaded["1"].attrs["device_elements"] == ["q0", "q1"]
    assert len(loaded["2"].attrs["device_elements"]) == 0
    assert "device_elements" not in loaded["3"].attrs
    assert dh.channels_of_device_element(loaded, "q0") == ["0", "1"]
    assert dh.channels_of_device_element(loaded, "q1") == ["1"]
    assert dh.channels_of_device_element(loaded, "q2") == []


def test_channels_of_device_element_finds_the_channels_written_from_acquisitions():
    # An acquisition has integer channel names and the attribute on the channels, as
    # the instrument coordinator gives it. The dataset v2 names the channels as text.
    acquisition = xr.Dataset(
        {
            0: _binned_channel(_S21_VALUES, "acq_index_0").assign_attrs(
                device_elements=["q0"]
            ),
            1: _binned_channel(_S21_VALUES, "acq_index_1").assign_attrs(
                device_elements=["q0", "q1"]
            ),
        }
    )

    dataset = dh.write_acquisition_v2(
        _v2_frame(), [acquisition], first_point=0, n_points=3, batched=True
    )

    assert dh.channels_of_device_element(dataset, "q0") == ["0", "1"]
    assert dh.channels_of_device_element(dataset, "q1") == ["1"]


def test_split_complex_into_i_and_q():
    split = dh.split_complex(dh.get_s21(_v2_s21_dataset()))

    assert list(split.data_vars) == ["I", "Q"]
    np.testing.assert_allclose(split["I"].values, _S21_VALUES.real)
    np.testing.assert_allclose(split["Q"].values, _S21_VALUES.imag)
    # The units come from the acquisition protocol of the channel.
    assert split["I"].attrs == {"long_name": "I", "units": "V"}
    assert split["Q"].attrs == {"long_name": "Q", "units": "V"}
    assert split["I"].dims == ("mc_point",)
    np.testing.assert_array_equal(split["x0"].values, [0.0, 1.0, 2.0])


def test_split_complex_into_magnitude_and_phase():
    s21 = dh.get_s21(_legacy_s21_dataset())

    split = dh.split_complex(s21, real_imag=False)

    assert list(split.data_vars) == ["Magnitude", "Phase"]
    np.testing.assert_allclose(split["Magnitude"].values, np.abs(_S21_VALUES))
    np.testing.assert_allclose(split["Phase"].values, np.angle(_S21_VALUES, deg=True))
    assert split["Magnitude"].attrs == {"long_name": "Magnitude", "units": "V"}
    assert split["Phase"].attrs == {"long_name": "Phase", "units": "deg"}


@pytest.mark.parametrize("real_imag", [True, False], ids=["IQ", "mag_phase"])
def test_split_complex_gives_back_the_legacy_variables(real_imag):
    units = ("V", "V") if real_imag else ("V", "deg")
    legacy = _legacy_s21_dataset(units=units)

    split = dh.split_complex(dh.get_s21(legacy), real_imag=real_imag)

    first, second = split.data_vars.values()
    np.testing.assert_allclose(first.values, legacy["y0"].values)
    np.testing.assert_allclose(second.values, legacy["y1"].values)
    assert second.attrs["units"] == units[1]


def test_split_complex_keeps_real_values_as_they_are():
    states = xr.DataArray(
        [0.0, 1.0, 1.0], dims="mc_point", name="0", attrs={"units": "state"}
    )

    split = dh.split_complex(states)

    assert list(split.data_vars) == ["0"]
    xr.testing.assert_identical(split["0"], states)


def _v2_dataset_with_channels(channels):
    """A dataset v2 of three points, with the given channels (name -> DataArray)."""
    return _v2_frame(n_points=3).assign(channels)


_COMPLEX_VALUES = np.array([3 + 4j, 5 + 12j, 8 + 15j])


def _complex_channel(**attrs):
    attrs = {"units": "V", "long_name": "Voltage 0", **attrs}
    return xr.DataArray(_COMPLEX_VALUES, dims="mc_point", attrs=attrs)


def test_to_legacy_dataset_gives_a_legacy_dataset_as_it_is():
    legacy = _legacy_s21_dataset()

    assert dh._to_legacy_dataset(legacy) is legacy


@pytest.mark.parametrize("marker", [True, False], ids=["marked", "unmarked"])
def test_to_legacy_dataset_splits_a_complex_channel_into_i_and_q(marker):
    dataset = _v2_dataset_with_channels({"0": _complex_channel(real_imag=True)})
    if not marker:
        del dataset.attrs[dh.DATASET_V2_ATTR]

    real = dh._to_legacy_dataset(dataset)

    assert list(real.data_vars) == ["y0", "y1"]
    np.testing.assert_array_equal(real["y0"].values, _COMPLEX_VALUES.real)
    np.testing.assert_array_equal(real["y1"].values, _COMPLEX_VALUES.imag)
    assert real["y0"].attrs == {
        "name": "Voltage 0 I",
        "long_name": "Voltage 0 I",
        "units": "V",
    }
    assert real["y1"].attrs["units"] == "V"
    assert real["y0"].dims == ("mc_point",)
    np.testing.assert_array_equal(real["x0"].values, [0.0, 1.0, 2.0])


def test_to_legacy_dataset_splits_a_complex_channel_into_magnitude_and_phase():
    dataset = _v2_dataset_with_channels({"0": _complex_channel(real_imag=False)})

    real = dh._to_legacy_dataset(dataset)

    np.testing.assert_allclose(real["y0"].values, [5.0, 13.0, 17.0])
    np.testing.assert_allclose(real["y1"].values, np.angle(_COMPLEX_VALUES, deg=True))
    assert real["y0"].attrs["name"] == "Voltage 0 Magnitude"
    assert real["y1"].attrs["units"] == "deg"


def test_to_legacy_dataset_uses_i_and_q_if_the_channel_does_not_say():
    dataset = _v2_dataset_with_channels({"0": _complex_channel()})

    real = dh._to_legacy_dataset(dataset)

    np.testing.assert_array_equal(real["y0"].values, _COMPLEX_VALUES.real)


@pytest.mark.parametrize("units", [("V", "V"), ("V", "deg")])
def test_to_legacy_dataset_gives_the_same_variables_as_the_legacy_dataset(units):
    # The first two variables are what a legacy dataset has as y0 and y1.
    legacy = _legacy_s21_dataset(units=units)
    channel = xr.DataArray(
        dh.get_s21(legacy).values,
        dims="mc_point",
        attrs={"units": "V", "real_imag": units[1] == "V"},
    )

    real = dh._to_legacy_dataset(_v2_dataset_with_channels({"0": channel}))

    np.testing.assert_allclose(real["y0"].values, legacy["y0"].values)
    np.testing.assert_allclose(real["y1"].values, legacy["y1"].values)


def test_to_legacy_dataset_keeps_a_real_channel():
    channel = xr.DataArray(
        [1.0, 2.0, 3.0],
        dims="mc_point",
        attrs={"units": "dBm", "long_name": "Power", "acq_channel": 0},
    )

    real = dh._to_legacy_dataset(_v2_dataset_with_channels({"0": channel}))

    assert list(real.data_vars) == ["y0"]
    np.testing.assert_array_equal(real["y0"].values, [1.0, 2.0, 3.0])
    # The name falls back to the long name. The other attributes are left out.
    assert real["y0"].attrs == {"name": "Power", "long_name": "Power", "units": "dBm"}


def test_to_legacy_dataset_names_a_channel_without_attributes():
    channel = xr.DataArray([1.0, 2.0, 3.0], dims="mc_point")

    real = dh._to_legacy_dataset(_v2_dataset_with_channels({"q0": channel}))

    assert real["y0"].attrs == {
        "name": "Channel q0",
        "long_name": "Channel q0",
        "units": "",
    }


def test_to_legacy_dataset_keeps_the_name_of_a_real_channel():
    channel = xr.DataArray(
        [1.0, 2.0, 3.0], dims="mc_point", attrs={"name": "signal", "units": "V"}
    )

    real = dh._to_legacy_dataset(_v2_dataset_with_channels({"0": channel}))

    assert real["y0"].attrs["name"] == "signal"


def test_to_legacy_dataset_numbers_the_variables_over_all_channels():
    dataset = _v2_dataset_with_channels(
        {
            "0": _complex_channel(real_imag=True),
            "1": xr.DataArray([1.0, 2.0, 3.0], dims="mc_point", attrs={"units": "V"}),
        }
    )
    original_names = list(dataset.data_vars)

    real = dh._to_legacy_dataset(dataset)

    assert list(real.data_vars) == ["y0", "y1", "y2"]
    np.testing.assert_array_equal(real["y2"].values, [1.0, 2.0, 3.0])
    assert real.attrs == dataset.attrs
    assert list(real.coords) == list(dataset.coords)
    # The given dataset is not changed.
    assert list(dataset.data_vars) == original_names


@pytest.mark.parametrize("saved", [False, True], ids=["in_memory", "saved_and_loaded"])
def test_to_legacy_dataset_numbers_the_channels_like_the_legacy_dataset(
    saved, tmp_path
):
    # MeasurementControl sorts the channels by their names before it makes y0, y1, ...
    # of a legacy dataset. Here the channel 0 is the last one that was written.
    dataset = _v2_s21_dataset(channels=(10, 2, 0))
    if saved:
        dh.write_dataset(tmp_path / "unsorted.nc", dataset)
        dataset = dh.load_dataset_from_path(tmp_path / "unsorted.nc")
    assert list(dataset.data_vars) == ["10", "2", "0"]

    real = dh._to_legacy_dataset(dataset)

    # The k-th channel that was written holds (k + 1) times _S21_VALUES.
    np.testing.assert_allclose(real["y0"].values, 3 * _S21_VALUES.real)  # channel 0
    np.testing.assert_allclose(real["y2"].values, 2 * _S21_VALUES.real)  # channel 2
    np.testing.assert_allclose(real["y4"].values, 1 * _S21_VALUES.real)  # channel 10


def test_to_legacy_dataset_sorts_channels_with_text_names_by_name():
    dataset = _v2_s21_dataset(channels=("q1", "q0"))

    real = dh._to_legacy_dataset(dataset)

    np.testing.assert_allclose(real["y0"].values, 2 * _S21_VALUES.real)  # channel q0
    np.testing.assert_allclose(real["y2"].values, 1 * _S21_VALUES.real)  # channel q1


def test_to_legacy_dataset_puts_channels_with_an_integer_name_before_text_names():
    # Two gettables can give a channel with an integer name and one with a text name.
    # Sorting them together would raise a TypeError.
    dataset = _v2_s21_dataset(channels=("q0", 3, 1))
    assert dataset["3"].attrs["acq_channel"] == 3

    real = dh._to_legacy_dataset(dataset)

    # The k-th channel that was written holds (k + 1) times _S21_VALUES.
    np.testing.assert_allclose(real["y0"].values, 3 * _S21_VALUES.real)  # channel 1
    np.testing.assert_allclose(real["y2"].values, 2 * _S21_VALUES.real)  # channel 3
    np.testing.assert_allclose(real["y4"].values, 1 * _S21_VALUES.real)  # channel q0


@pytest.mark.parametrize(
    "protocol", ["TriggerCount", "Timetag", "ThresholdedAcquisition"]
)
def test_to_legacy_dataset_gives_one_variable_for_a_real_protocol_as_the_legacy_dataset(
    protocol,
):
    # The instrument gives complex numbers, of which only the real part counts.
    states = xr.DataArray(
        [1 + 0j, 0j, 1 + 0j], dims="mc_point", attrs={"acq_protocol": protocol}
    )
    dataset = _v2_dataset_with_channels({"0": states, "1": _complex_channel()})

    real = dh._to_legacy_dataset(dataset)

    assert list(real.data_vars) == ["y0", "y1", "y2"]
    np.testing.assert_array_equal(real["y0"].values, [1.0, 0.0, 1.0])
    assert not np.iscomplexobj(real["y0"])
    np.testing.assert_array_equal(real["y1"].values, _COMPLEX_VALUES.real)


@pytest.mark.parametrize(
    ("first_channel", "name_of_trace"),
    [(False, "0"), (True, "1")],
    ids=["first", "second"],
)
def test_to_legacy_dataset_rejects_any_channel_with_other_dimensions(
    first_channel, name_of_trace
):
    # The variables must keep the numbers they have in a legacy dataset, so a channel
    # is not left out, also if it comes after a channel that can be converted.
    trace = xr.DataArray(np.ones((3, 4), dtype=complex), dims=("mc_point", "trace"))
    channels = {"0": trace}
    if first_channel:
        channels = {"0": xr.DataArray([1.0, 2.0, 3.0], dims="mc_point"), "1": trace}

    with pytest.raises(
        ValueError, match=f"Channel '{name_of_trace}' has the dimensions"
    ):
        dh._to_legacy_dataset(_v2_dataset_with_channels(channels))


def test_add_channels_v2_single_channel():
    frame = _v2_frame(n_points=4)
    acquisition = xr.Dataset(
        {"q0.ro": _binned_channel([1 + 2j, 3 + 4j], "acq_index_q0.ro")}
    )

    dataset = dh.add_channels_v2(frame, acquisition)

    assert set(dataset.data_vars) == {"q0.ro"}
    channel = dataset["q0.ro"]
    assert channel.dims == ("mc_point", "acq_index_q0.ro")
    assert channel.shape == (4, 2)
    assert channel.dtype == np.complex128
    assert np.isnan(channel.values.real).all()
    assert np.isnan(channel.values.imag).all()
    assert channel.attrs == {
        "acq_protocol": "SSBIntegrationComplex",
        "acq_index_dim_name": "acq_index_q0.ro",
        "long_name": "Voltage q0.ro",
        "units": "V",
    }
    np.testing.assert_array_equal(dataset["acq_index_q0.ro"].values, [0, 1])
    assert "mc_point" not in dataset.variables
    assert set(dataset.coords) == {"x0", "acq_index_q0.ro"}


def test_add_channels_v2_turns_integer_names_into_text_and_keeps_the_original():
    frame = _v2_frame(n_points=3)
    acquisition = xr.Dataset(
        {
            "q0.ro": _binned_channel([1 + 1j], "acq_index_q0.ro"),
            1: _binned_channel([2 + 2j, 3 + 3j], "acq_index_1"),
        }
    )

    dataset = dh.add_channels_v2(frame, acquisition)

    # Only text names can be saved to disk, so the name 1 becomes "1".
    assert set(dataset.data_vars) == {"q0.ro", "1"}
    # One acquisition per point: no acquisition index dimension, as when batched.
    assert dataset["q0.ro"].dims == ("mc_point",)
    assert dataset["1"].dims == ("mc_point", "acq_index_1")
    assert dataset["q0.ro"].shape == (3,)
    assert dataset["1"].shape == (3, 2)
    assert dataset["1"].attrs["acq_index_dim_name"] == "acq_index_1"
    # The original name is kept, with its type, in the attribute acq_channel.
    assert dataset["1"].attrs["acq_channel"] == 1
    assert isinstance(dataset["1"].attrs["acq_channel"], int)
    assert "acq_channel" not in dataset["q0.ro"].attrs


def test_add_channels_v2_gives_each_channel_a_long_name_and_empty_units():
    acquisition = xr.Dataset(
        {
            "q0.ro": _binned_channel([1 + 1j], "acq_index_q0.ro", "Timetag"),
            1: _binned_channel([2 + 2j], "acq_index_1", "Timetag"),
        }
    )

    dataset = dh.add_channels_v2(_v2_frame(), acquisition)

    # The long name is the name of the channel, as text. The protocol Timetag and the
    # acquisition give no units.
    assert dataset["q0.ro"].attrs["long_name"] == "q0.ro"
    assert dataset["q0.ro"].attrs["units"] == ""
    assert dataset["1"].attrs["long_name"] == "1"
    assert dataset["1"].attrs["units"] == ""


def test_add_channels_v2_keeps_a_long_name_and_units_that_the_acquisition_has():
    channel = _binned_channel([1 + 1j], "acq_index_q0")
    channel.attrs.update(long_name="Signal", units="V")

    dataset = dh.add_channels_v2(_v2_frame(), xr.Dataset({"q0": channel}))

    assert dataset["q0"].attrs["long_name"] == "Signal"
    assert dataset["q0"].attrs["units"] == "V"


@pytest.mark.parametrize(
    "protocol, units, long_name",
    [
        ("SSBIntegrationComplex", "V", "Voltage 0"),
        ("WeightedIntegratedSeparated", "V", "Voltage 0"),
        ("NumericalSeparatedWeightedIntegration", "V", "Voltage 0"),
        ("NumericalWeightedIntegration", "V", "Voltage 0"),
        ("Trace", "V", "Voltage 0"),
        ("ThresholdedAcquisition", "", "State 0"),
        ("WeightedThresholdedAcquisition", "", "State 0"),
        ("TriggerCount", "", "Counts 0"),
    ],
)
def test_add_channels_v2_labels_a_channel_from_its_protocol(protocol, units, long_name):
    acquisition = xr.Dataset({0: _binned_channel([1 + 1j], "acq_index_0", protocol)})

    dataset = dh.add_channels_v2(_v2_frame(), acquisition)

    assert dataset["0"].attrs["units"] == units
    assert dataset["0"].attrs["long_name"] == long_name


@pytest.mark.parametrize(
    "protocol",
    [
        "Timetag",
        "TimetagTrace",
        "ThresholdedTriggerCount",
        "DualThresholdedTriggerCount",
        None,
    ],
)
def test_add_channels_v2_keeps_the_default_labels_for_the_other_protocols(protocol):
    channel = _binned_channel([1 + 1j], "acq_index_0", protocol)
    if protocol is None:
        del channel.attrs["acq_protocol"]

    dataset = dh.add_channels_v2(_v2_frame(), xr.Dataset({0: channel}))

    assert dataset["0"].attrs["long_name"] == "0"
    assert dataset["0"].attrs["units"] == ""


def test_add_channels_v2_attributes_of_the_acquisition_win_over_the_protocol_labels():
    channel = _binned_channel([1 + 1j], "acq_index_0", "SSBIntegrationComplex")
    channel.attrs.update(units="mV", long_name="My signal")

    dataset = dh.add_channels_v2(_v2_frame(), xr.Dataset({0: channel}))

    assert dataset["0"].attrs["units"] == "mV"
    assert dataset["0"].attrs["long_name"] == "My signal"


def test_add_channels_v2_rejects_names_that_are_equal_once_integers_are_text():
    frame = _v2_frame()
    acquisition = xr.Dataset(
        {
            0: _binned_channel([1 + 1j], "acq_index_a"),
            "0": _binned_channel([2 + 2j], "acq_index_b"),
        }
    )

    with pytest.raises(ValueError, match="same name once integer names are turned"):
        dh.add_channels_v2(frame, acquisition)

    assert len(frame.data_vars) == 0


def test_add_channels_v2_takes_one_acquisition_per_gettable():
    first = xr.Dataset({"q0.ro": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0.ro")})
    second = xr.Dataset({"q1.ro": _binned_channel([3 + 3j], "acq_index_q1.ro")})

    dataset = dh.add_channels_v2(_v2_frame(n_points=3), [first, second])

    assert set(dataset.data_vars) == {"q0.ro", "q1.ro"}
    assert dataset["q0.ro"].dims == ("mc_point", "acq_index_q0.ro")
    assert dataset["q1.ro"].dims == ("mc_point",)
    assert dataset["q0.ro"].shape == (3, 2)
    assert dataset["q1.ro"].shape == (3,)


def test_add_channels_v2_refuses_two_gettables_with_the_same_integer_channel():
    # Both gettables use the default channel 0, which is the normal mistake.
    first = xr.Dataset({0: _binned_channel([1 + 1j], "acq_index_0")})
    second = xr.Dataset({0: _binned_channel([2 + 2j], "acq_index_0")})
    frame = _v2_frame()

    with pytest.raises(ValueError, match="A channel can come from one gettable only"):
        dh.add_channels_v2(frame, [first, second])

    assert len(frame.data_vars) == 0


def test_add_channels_v2_refuses_gettables_whose_dimensions_cannot_be_combined():
    first = xr.Dataset({"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_shared")})
    second = xr.Dataset(
        {"q1": _binned_channel([3 + 3j, 4 + 4j, 5 + 5j], "acq_index_shared")}
    )

    with pytest.raises(ValueError, match="cannot be combined"):
        dh.add_channels_v2(_v2_frame(), [first, second])


def test_add_channels_v2_rejects_a_list_with_something_that_is_not_a_dataset():
    first = xr.Dataset({"q0": _binned_channel([1 + 1j], "acq_index_q0")})

    with pytest.raises(ValueError, match="must be an xarray.Dataset"):
        dh.add_channels_v2(_v2_frame(), [first, None])


def test_add_channels_v2_rejects_an_empty_list_of_acquisitions():
    with pytest.raises(ValueError, match="no data variables"):
        dh.add_channels_v2(_v2_frame(), [])


@pytest.mark.parametrize("dtype", [np.complex64, np.complex128, np.float32, np.float64])
def test_add_channels_v2_keeps_complex_and_float_types(dtype):
    acquisition = xr.Dataset(
        {"q0": _binned_channel(np.array([1, 2], dtype=dtype), "acq_index_q0")}
    )

    dataset = dh.add_channels_v2(_v2_frame(), acquisition)

    assert dataset["q0"].dtype == dtype
    assert np.isnan(dataset["q0"].values).all()


@pytest.mark.parametrize(
    ("dtype", "expected_dtype"),
    [
        (np.bool_, np.float32),
        (np.int8, np.float32),
        (np.uint8, np.float32),
        (np.int16, np.float32),
        (np.int32, np.float64),
        (np.int64, np.float64),
        (np.uint64, np.float64),
    ],
)
def test_add_channels_v2_makes_integer_and_boolean_channels_float(
    dtype, expected_dtype
):
    acquisition = xr.Dataset(
        {"q0": _binned_channel(np.array([0, 1], dtype=dtype), "acq_index_q0")}
    )

    dataset = dh.add_channels_v2(_v2_frame(), acquisition)

    assert dataset["q0"].dtype == expected_dtype
    assert np.isnan(dataset["q0"].values).all()


@pytest.mark.parametrize("trace_dim", ["trace_index_0", "time_0"])
def test_add_channels_v2_keeps_the_real_values_of_a_trace_axis(trace_dim):
    trace = _trace_channel(5, trace_dim, "acq_index_0")
    acquisition = xr.Dataset({0: trace})

    dataset = dh.add_channels_v2(_v2_frame(n_points=3), acquisition)

    # One trace per point: the acquisition index dimension of length 1 is left out.
    assert dataset["0"].dims == ("mc_point", trace_dim)
    assert dataset["0"].shape == (3, 5)
    assert dataset["0"].attrs["acq_protocol"] == "Trace"
    # The axis is copied as it is. It is not replaced by 0, 1, 2, ...
    np.testing.assert_array_equal(dataset[trace_dim].values, 2e-9 + np.arange(5) * 1e-9)
    assert dataset[trace_dim].dims == (trace_dim,)
    assert "acq_index_0" not in dataset.variables


def test_add_channels_v2_channels_that_share_one_acquisition_dimension():
    shared = "acq_index_0_1"
    attrs = {"acq_protocol": "SSBIntegrationComplex", "acq_index_dim_name": shared}
    acquisition = xr.Dataset(
        data_vars={
            0: (shared, np.array([1 + 1j, 2 + 2j, 3 + 3j]), attrs),
            1: (shared, np.array([4 + 4j, 5 + 5j, 6 + 6j]), attrs),
        },
        coords={shared: [0, 1, 2], "repetition": (shared, [10, 20, 30])},
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=2), acquisition)

    assert dataset["0"].dims == dataset["1"].dims == ("mc_point", shared)
    assert dataset["0"].shape == dataset["1"].shape == (2, 3)
    assert dataset.sizes[shared] == 3
    # The index of the shared dimension is the same for every point: copied once.
    np.testing.assert_array_equal(dataset[shared].values, [0, 1, 2])
    assert dataset[shared].dims == (shared,)
    # The other coordinates can change between points, so each point gets its own.
    assert dataset["repetition"].dims == ("mc_point", shared)
    assert dataset["repetition"].shape == (2, 3)
    assert set(dataset.coords) == {"x0", shared, "repetition"}


def test_add_channels_v2_keeps_the_frame_and_does_not_change_the_input():
    xpar = ManualParameter("x", unit="s", label="Time")
    frame = dh.initialize_dataset_v2(
        [xpar], [np.arange(3.0)], experiment_attrs={"name": "demo", "history": ["a"]}
    )
    before = frame.copy(deep=True)
    acquisition = xr.Dataset({"q0": _binned_channel([1 + 1j], "acq_index_q0")})

    dataset = dh.add_channels_v2(frame, acquisition)

    xr.testing.assert_identical(frame, before)
    assert dataset.attrs == frame.attrs
    assert dataset["x0"].attrs == frame["x0"].attrs
    np.testing.assert_array_equal(dataset["x0"].values, frame["x0"].values)
    assert not np.shares_memory(dataset["x0"].values, frame["x0"].values)
    dataset.attrs["history"].append("b")
    assert frame.attrs["history"] == ["a"]


def test_add_channels_v2_does_not_use_or_share_the_values_of_the_acquisition():
    acquisition = xr.Dataset(
        {"q0": _binned_channel([5 + 5j, 6 + 6j], "acq_index_q0")},
        coords={"repetition": ("acq_index_q0", [10, 20])},
    )

    dataset = dh.add_channels_v2(_v2_frame(), acquisition)

    assert np.isnan(dataset["q0"].values).all()
    # The acquisition is not changed, and the dataset does not share its memory.
    np.testing.assert_array_equal(acquisition["q0"].values, [5 + 5j, 6 + 6j])
    for name in ("acq_index_q0", "repetition"):
        assert not np.shares_memory(acquisition[name].values, dataset[name].values)
    dataset["repetition"].values[0] = 42
    np.testing.assert_array_equal(acquisition["repetition"].values, [10, 20])


def test_add_channels_v2_does_not_share_nested_channel_attributes():
    attrs = {"acq_protocol": "SSBIntegrationComplex", "tags": ["a"]}
    channel = xr.DataArray([1 + 1j], dims=["acq_index_q0"], attrs=attrs)

    dataset = dh.add_channels_v2(_v2_frame(), xr.Dataset({"q0": channel}))
    dataset["q0"].attrs["tags"].append("b")

    assert attrs["tags"] == ["a"]


def test_add_channels_v2_without_points():
    frame = dh.initialize_dataset_v2([ManualParameter("x", unit="s")], [np.zeros(0)])
    acquisition = xr.Dataset({"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0")})

    dataset = dh.add_channels_v2(frame, acquisition)

    assert dataset["q0"].shape == (0, 2)
    assert dataset["q0"].dims == ("mc_point", "acq_index_q0")


def test_add_channels_v2_channel_without_dimensions_and_scalar_coordinate():
    acquisition = xr.Dataset(
        {"q0": xr.DataArray(np.float64(1.5), attrs={"acq_protocol": "TriggerCount"})},
        coords={"label": 3},
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=4), acquisition)

    assert dataset["q0"].dims == ("mc_point",)
    assert dataset["q0"].shape == (4,)
    assert np.isnan(dataset["q0"].values).all()
    assert dataset["q0"].attrs == {
        "acq_protocol": "TriggerCount",
        "long_name": "Counts q0",
        "units": "",
    }
    # A coordinate without dimensions can also change between points.
    assert dataset["label"].dims == ("mc_point",)
    assert dataset["label"].shape == (4,)
    assert np.isnan(dataset["label"].values).all()


@pytest.mark.parametrize(
    "acquisition",
    [
        xr.Dataset({"x0": _binned_channel([1 + 1j], "acq_index_x0")}),
        xr.Dataset({"mc_point": _binned_channel([1 + 1j], "acq_index_a")}),
    ],
    ids=["channel-named-like-a-coordinate", "channel-named-like-the-sweep-dimension"],
)
def test_add_channels_v2_rejects_a_channel_name_that_is_already_used(acquisition):
    frame = _v2_frame()

    with pytest.raises(ValueError, match="names that the dataset already has"):
        dh.add_channels_v2(frame, acquisition)

    assert len(frame.data_vars) == 0


@pytest.mark.parametrize(
    "acquisition",
    [
        xr.Dataset(
            {"q0": _binned_channel([1 + 1j], "acq_index_q0")},
            coords={"x0": ("acq_index_q0", [1.0])},
        ),
        xr.Dataset({"q0": xr.DataArray(np.zeros(2), dims=["mc_point"])}),
    ],
    ids=["coordinate-named-like-a-settable", "dimension-named-like-the-sweep"],
)
def test_add_channels_v2_rejects_a_coordinate_or_dimension_that_is_already_used(
    acquisition,
):
    with pytest.raises(ValueError, match="names that the dataset already has"):
        dh.add_channels_v2(_v2_frame(), acquisition)


@pytest.mark.parametrize(
    "acquisition",
    [
        None,
        {"q0": 1.0},
        np.zeros(3),
        xr.DataArray([1.0], dims=["acq_index_q0"]),
    ],
    ids=["none", "dict", "ndarray", "dataarray"],
)
def test_add_channels_v2_rejects_an_acquisition_that_is_not_a_dataset(acquisition):
    with pytest.raises(ValueError, match="must be an xarray.Dataset"):
        dh.add_channels_v2(_v2_frame(), acquisition)


@pytest.mark.parametrize(
    "acquisition",
    [xr.Dataset(), xr.Dataset(coords={"acq_index_q0": [0, 1]})],
    ids=["empty", "only-coordinates"],
)
def test_add_channels_v2_rejects_an_acquisition_without_variables(acquisition):
    with pytest.raises(ValueError, match="no data variables"):
        dh.add_channels_v2(_v2_frame(), acquisition)


@pytest.mark.parametrize("second_channel", ["q0", "q1"])
def test_add_channels_v2_rejects_a_dataset_that_already_has_channels(second_channel):
    first = xr.Dataset({"q0": _binned_channel([1 + 1j], "acq_index_q0")})
    second = xr.Dataset({second_channel: _binned_channel([1 + 1j], "acq_index_other")})
    dataset = dh.add_channels_v2(_v2_frame(), first)

    with pytest.raises(ValueError, match="already has channels"):
        dh.add_channels_v2(dataset, second)


def test_add_channels_v2_rejects_a_dataset_without_the_sweep_dimension():
    xpar = ManualParameter("x", unit="m")
    legacy = dh.initialize_dataset([xpar], [np.arange(3.0)], [ManualParameter("y")])
    acquisition = xr.Dataset({"q0": _binned_channel([1 + 1j], "acq_index_q0")})

    with pytest.raises(ValueError, match="no 'mc_point' dimension"):
        dh.add_channels_v2(legacy, acquisition)


def test_add_channels_v2_rejects_a_channel_that_cannot_hold_nan():
    acquisition = xr.Dataset(
        {"q0": xr.DataArray(np.array(["a", "b"]), dims=["acq_index_q0"])}
    )

    with pytest.raises(ValueError, match="Channel 'q0' has values of type"):
        dh.add_channels_v2(_v2_frame(), acquisition)


def test_add_channels_v2_stores_a_coordinate_of_the_acquisition_per_point():
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0")},
        coords={"amp": ("acq_index_q0", [0.1, 0.2])},
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=4), acquisition)

    # The value of amp can be different at every point, so every point gets its own.
    assert dataset["amp"].dims == ("mc_point", "acq_index_q0")
    assert dataset["amp"].shape == (4, 2)
    assert dataset["amp"].dtype == np.float64
    assert np.isnan(dataset["amp"].values).all()
    # The index of the acquisition dimension is the same for every point: copied once.
    assert dataset["acq_index_q0"].dims == ("acq_index_q0",)
    np.testing.assert_array_equal(dataset["acq_index_q0"].values, [0, 1])


def test_add_channels_v2_makes_an_integer_coordinate_float_to_hold_nan():
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0")},
        coords={"repetition": ("acq_index_q0", [10, 20])},
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=3), acquisition)

    assert dataset["repetition"].dtype == np.float64
    assert np.isnan(dataset["repetition"].values).all()


def test_add_channels_v2_rejects_a_coordinate_that_cannot_hold_nan():
    # Dates have no label rule and no NaN, so they are refused with a clear error.
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1 + 1j], "acq_index_q0")},
        coords={
            "when": ("acq_index_q0", np.array(["2026-01-01"], dtype="datetime64[ns]"))
        },
    )

    with pytest.raises(ValueError, match="Coordinate 'when' has values of type"):
        dh.add_channels_v2(_v2_frame(), acquisition)


def test_add_channels_v2_batched_channel_has_only_the_sweep_dimension():
    # A batch of three points. The acquisition index is the sweep itself, so the
    # channel must not get a second dimension: (31,) and not (31, 3).
    acquisition = xr.Dataset(
        {"q0.ro": _binned_channel([1 + 1j, 2 + 2j, 3 + 3j], "acq_index_q0.ro")}
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=31), acquisition, batched=True)

    channel = dataset["q0.ro"]
    assert channel.dims == ("mc_point",)
    assert channel.shape == (31,)
    assert channel.dtype == np.complex128
    assert np.isnan(channel.values).all()
    assert channel.attrs["acq_protocol"] == "SSBIntegrationComplex"
    assert channel.attrs["long_name"] == "Voltage q0.ro"
    assert channel.attrs["units"] == "V"
    assert "acq_index_q0.ro" not in dataset.variables
    assert "acq_index_q0.ro" not in dataset.sizes


def test_add_channels_v2_batched_channel_with_two_dimensions_has_only_the_sweep():
    # The points of a batch are the row-major flatten of the whole channel array.
    channel = xr.DataArray(
        np.zeros((4, 2), dtype=complex),
        dims=["a_repetition_index", "an_acq_index"],
        coords={"a_repetition_index": np.arange(4), "an_acq_index": np.arange(2)},
        attrs={"acq_protocol": "SSBIntegrationComplex"},
    )

    dataset = dh.add_channels_v2(
        _v2_frame(n_points=16), xr.Dataset({"q0": channel}), batched=True
    )

    assert dataset["q0"].dims == ("mc_point",)
    assert dataset["q0"].shape == (16,)
    assert set(dataset.sizes) == {"mc_point"}


def test_add_channels_v2_batched_coordinate_is_stored_per_point():
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1 + 1j, 2 + 2j, 3 + 3j], "acq_index_q0")},
        coords={"amp": ("acq_index_q0", [0.1, 0.2, 0.3])},
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=6), acquisition, batched=True)

    assert dataset["amp"].dims == ("mc_point",)
    assert dataset["amp"].shape == (6,)
    assert np.isnan(dataset["amp"].values).all()
    assert set(dataset.coords) == {"x0", "amp"}


def test_dataset_v2_has_the_same_shape_for_iterative_and_batched():
    # One acquisition per point, with a coordinate. Run iteratively, every point is
    # its own acquisition; batched, one acquisition holds all points. The dataset
    # must be the same.
    points = [1 + 1j, 2 + 2j, 3 + 3j]
    amps = [0.1, 0.2, 0.3]
    iterative = _v2_frame(n_points=3)
    for k, (value, amp) in enumerate(zip(points, amps)):
        acquisition = xr.Dataset(
            {"q0": _binned_channel([value], "acq_index_q0")},
            coords={"amp": ("acq_index_q0", [amp])},
        )
        if k == 0:
            iterative = dh.add_channels_v2(iterative, acquisition)
        point = dh._one_point(acquisition)
        iterative["q0"].values[k] = point["q0"].values[0]
        iterative["amp"].values[k] = point["amp"].values[0]
    batch = xr.Dataset(
        {"q0": _binned_channel(points, "acq_index_q0")},
        coords={"amp": ("acq_index_q0", amps)},
    )
    batched = dh.add_channels_v2(_v2_frame(n_points=3), batch, batched=True)
    batched["q0"].values[:] = points
    batched["amp"].values[:] = amps

    for name in ("q0", "amp"):
        assert iterative[name].dims == batched[name].dims == ("mc_point",)
        np.testing.assert_array_equal(iterative[name].values, batched[name].values)
    assert set(iterative.coords) == set(batched.coords) == {"x0", "amp"}


def test_add_channels_v2_keeps_an_acquisition_dimension_with_more_acquisitions():
    # Several acquisitions per point (for example two quadratures) are real data of
    # the point, so their dimension and coordinate stay.
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0")},
        coords={"quadrature": ("acq_index_q0", [0.0, 1.0])},
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=3), acquisition)

    assert dataset["q0"].dims == ("mc_point", "acq_index_q0")
    assert dataset["quadrature"].dims == ("mc_point", "acq_index_q0")


def test_add_channels_v2_batched_coordinate_on_one_of_two_dimensions_is_per_point():
    # The coordinate has one value per column. Once the channel is flattened, every
    # point has its own value, so it is stored along the sweep.
    channel = xr.DataArray(
        np.zeros((4, 2), dtype=complex),
        dims=["a_repetition_index", "an_acq_index"],
        attrs={"acq_protocol": "SSBIntegrationComplex"},
    )
    acquisition = xr.Dataset(
        {"q0": channel}, coords={"phase": ("an_acq_index", [0.0, 3.14])}
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=8), acquisition, batched=True)

    assert dataset["phase"].dims == ("mc_point",)
    assert dataset["phase"].shape == (8,)


def test_add_channels_v2_batched_coordinate_without_dimensions_is_per_point():
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0")}, coords={"label": 3}
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=5), acquisition, batched=True)

    assert dataset["label"].dims == ("mc_point",)
    assert dataset["label"].shape == (5,)


def test_add_channels_v2_batched_rejects_a_coordinate_that_no_channel_can_flatten():
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0")},
        coords={"info": ("other_dim", [1.0, 2.0, 3.0])},
    )
    frame = _v2_frame(n_points=5)

    with pytest.raises(
        ValueError, match="Coordinate 'info' cannot be stored per point"
    ):
        dh.add_channels_v2(frame, acquisition, batched=True)

    assert len(frame.data_vars) == 0


def _two_channels_with_dimensions(second_dims):
    first = xr.DataArray(
        np.zeros((2, 3), dtype=complex),
        dims=["a", "b"],
        attrs={"acq_protocol": "SSBIntegrationComplex"},
    )
    shape = (2, 3) if second_dims == ["a", "b"] else (3, 2)
    second = xr.DataArray(
        np.zeros(shape, dtype=complex),
        dims=second_dims,
        attrs={"acq_protocol": "SSBIntegrationComplex"},
    )
    return xr.Dataset(
        {"first": first, "second": second}, coords={"amp": ("b", [10.0, 20.0, 30.0])}
    )


def test_add_channels_v2_batched_coordinate_is_shared_by_channels_with_equal_order():
    acquisition = _two_channels_with_dimensions(["a", "b"])

    dataset = dh.add_channels_v2(_v2_frame(n_points=6), acquisition, batched=True)

    assert dataset["amp"].dims == ("mc_point",)


def test_add_channels_v2_batched_rejects_a_coordinate_flattened_differently():
    # The channels list the dimensions a, b and b, a. Point k is another cell of the
    # acquisition in each channel, so one value of amp cannot describe both.
    acquisition = _two_channels_with_dimensions(["b", "a"])
    frame = _v2_frame(n_points=6)

    with pytest.raises(ValueError, match=r"Coordinate 'amp'.*another order"):
        dh.add_channels_v2(frame, acquisition, batched=True)

    assert not frame.data_vars


def test_add_channels_v2_batched_gettables_may_share_a_dimension_name():
    # The dimensions are flattened away, so they can have another size in each gettable.
    first = xr.Dataset(
        {
            "a": xr.DataArray(
                np.zeros(6, dtype=complex),
                dims=["repetition"],
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        }
    )
    second = xr.Dataset(
        {
            "b": xr.DataArray(
                np.zeros((3, 2), dtype=complex),
                dims=["repetition", "acq_index_b"],
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        }
    )

    dataset = dh.add_channels_v2(_v2_frame(n_points=12), [first, second], batched=True)

    assert list(dataset.data_vars) == ["a", "b"]
    assert dataset["a"].dims == dataset["b"].dims == ("mc_point",)
    assert dataset["a"].shape == dataset["b"].shape == (12,)


def test_add_channels_v2_batched_refuses_gettables_with_another_number_of_points():
    first = xr.Dataset(
        {"a": _binned_channel(np.zeros(3, dtype=complex), "acq_index_a")}
    )
    second = xr.Dataset(
        {"b": _binned_channel(np.zeros(4, dtype=complex), "acq_index_b")}
    )

    with pytest.raises(ValueError, match="cannot be combined"):
        dh.add_channels_v2(_v2_frame(n_points=8), [first, second], batched=True)


def test_grow_dataset_v2_doubles_the_points_and_fills_the_new_ones_with_nan():
    dataset = _v2_dataset_with_values(n_points=3)

    grown = dh.grow_dataset_v2(dataset)

    assert grown.sizes["mc_point"] == 6
    assert {k: v for k, v in grown.sizes.items() if k != "mc_point"} == {
        k: v for k, v in dataset.sizes.items() if k != "mc_point"
    }
    assert set(grown.variables) == set(dataset.variables)
    for name in dataset.variables:
        assert grown[name].dims == dataset[name].dims
        assert grown[name].attrs == dataset[name].attrs
        if "mc_point" in dataset[name].dims:
            np.testing.assert_array_equal(grown[name].values[:3], dataset[name].values)
            assert np.isnan(grown[name].values[3:]).all()
        else:
            # Coordinates of the acquisition do not depend on the point.
            np.testing.assert_array_equal(grown[name].values, dataset[name].values)
    assert grown.attrs == dataset.attrs
    assert set(grown.coords) == set(dataset.coords)
    assert "mc_point" not in grown.variables


def test_grow_dataset_v2_makes_integer_setpoints_float_to_hold_nan():
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("n", unit="")], [np.array([1, 2, 3])]
    )

    grown = dh.grow_dataset_v2(dataset)

    assert grown["x0"].dtype == np.float64
    np.testing.assert_array_equal(grown["x0"].values[:3], [1, 2, 3])
    assert np.isnan(grown["x0"].values[3:]).all()


def test_grow_dataset_v2_from_no_points_gives_one_point():
    dataset = dh.add_channels_v2(
        dh.initialize_dataset_v2([ManualParameter("x", unit="s")], [np.zeros(0)]),
        xr.Dataset({"q0": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0")}),
    )

    sizes = []
    for _ in range(4):
        dataset = dh.grow_dataset_v2(dataset)
        sizes.append(dataset.sizes["mc_point"])

    assert sizes == [1, 2, 4, 8]
    assert dataset["q0"].shape == (8, 2)
    assert np.isnan(dataset["x0"].values).all()
    assert dataset["x0"].attrs["units"] == "s"
    assert "tuid" in dataset.attrs


def test_grow_dataset_v2_returns_a_new_object_that_shares_nothing():
    dataset = _v2_dataset_with_values()

    grown = dh.grow_dataset_v2(dataset)

    assert grown is not dataset
    checked = _assert_no_shared_memory(grown, dataset)
    assert {"x0", "x1", "q0.ro", "1", "repetition"} <= set(checked)
    grown.attrs["name"] = "changed"
    grown.attrs["history"].append("changed")
    grown["x0"].attrs["units"] = "changed"
    assert dataset.attrs["name"] == "demo"
    assert dataset.attrs["history"] == ["created"]
    assert dataset["x0"].attrs["units"] == "s"


def test_grow_dataset_v2_keeps_attributes_when_xarray_is_set_to_drop_them():
    dataset = _v2_dataset_with_values()

    with xr.set_options(keep_attrs=False):
        grown = dh.grow_dataset_v2(dataset)

    assert grown.attrs == dataset.attrs
    for name in dataset.variables:
        assert grown[name].attrs == dataset[name].attrs


def test_grow_dataset_v2_does_not_change_the_global_keep_attrs_option(monkeypatch):
    # The option is global to the whole process. Changing it, even for a moment,
    # would also change what other threads get from xarray.
    seen = []
    original_pad = xr.Dataset.pad

    def pad_that_records_the_option(self, *args, **kwargs):
        seen.append(xr.get_options()["keep_attrs"])
        return original_pad(self, *args, **kwargs)

    monkeypatch.setattr(xr.Dataset, "pad", pad_that_records_the_option)

    dh.grow_dataset_v2(_v2_dataset_with_values())

    assert seen == ["default"]


def test_grow_dataset_v2_requires_the_sweep_dimension():
    with pytest.raises(ValueError, match="no 'mc_point' dimension"):
        dh.grow_dataset_v2(xr.Dataset({"a": ("dim_0", [1.0, 2.0])}))


def test_trim_dataset_v2_keeps_the_first_points():
    dataset = dh.grow_dataset_v2(_v2_dataset_with_values(n_points=3))

    trimmed = dh.trim_dataset_v2(dataset, 2)

    assert trimmed.sizes["mc_point"] == 2
    assert set(trimmed.variables) == set(dataset.variables)
    for name in dataset.variables:
        assert trimmed[name].dims == dataset[name].dims
        assert trimmed[name].attrs == dataset[name].attrs
        if "mc_point" in dataset[name].dims:
            np.testing.assert_array_equal(
                trimmed[name].values, dataset[name].values[:2]
            )
        else:
            np.testing.assert_array_equal(trimmed[name].values, dataset[name].values)
    assert trimmed.attrs == dataset.attrs
    assert set(trimmed.coords) == set(dataset.coords)
    assert "mc_point" not in trimmed.variables


@pytest.mark.parametrize("n_points", [0, 6])
def test_trim_dataset_v2_accepts_zero_and_all_points(n_points):
    dataset = dh.grow_dataset_v2(_v2_dataset_with_values(n_points=3))

    trimmed = dh.trim_dataset_v2(dataset, n_points)

    assert trimmed.sizes["mc_point"] == n_points
    assert trimmed["x0"].attrs == dataset["x0"].attrs
    assert trimmed.attrs == dataset.attrs


@pytest.mark.parametrize("n_points", [-1, 7])
def test_trim_dataset_v2_rejects_a_count_below_zero_or_above_the_size(n_points):
    dataset = dh.grow_dataset_v2(_v2_dataset_with_values(n_points=3))

    with pytest.raises(ValueError, match="between 0 and 6"):
        dh.trim_dataset_v2(dataset, n_points)


def test_trim_dataset_v2_returns_a_new_object_that_shares_nothing():
    dataset = _v2_dataset_with_values(n_points=3)

    trimmed = dh.trim_dataset_v2(dataset, 3)

    assert trimmed is not dataset
    xr.testing.assert_identical(trimmed, dataset)
    checked = _assert_no_shared_memory(trimmed, dataset)
    assert {"x0", "x1", "q0.ro", "1", "repetition"} <= set(checked)
    trimmed["x0"].values[0] = 99.0
    trimmed.attrs["history"].append("changed")
    assert dataset["x0"].values[0] == 0.0
    assert dataset.attrs["history"] == ["created"]


def test_trim_dataset_v2_requires_the_sweep_dimension():
    with pytest.raises(ValueError, match="no 'mc_point' dimension"):
        dh.trim_dataset_v2(xr.Dataset({"a": ("dim_0", [1.0, 2.0])}), 1)


@pytest.mark.parametrize("n_start_points", [0, 2])
def test_dataset_v2_adaptive_sweep_grows_then_trims(n_start_points):
    # The number of points is not known in advance: grow when the next point does not
    # fit and trim to the number of points that were taken.
    frame = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="s", label="Time")], [np.zeros(n_start_points)]
    )
    dataset = dh.add_channels_v2(
        frame, xr.Dataset({"q0": _binned_channel([0j], "acq_index_q0")})
    )
    values = np.linspace(0.0, 1.0, 11)

    for n_taken, value in enumerate(values):
        while dataset.sizes["mc_point"] < n_taken + 1:
            size_before = dataset.sizes["mc_point"]
            dataset = dh.grow_dataset_v2(dataset)
            # Fail here, and not by looping forever, if growing adds no point.
            assert dataset.sizes["mc_point"] > size_before
        dataset["x0"].values[n_taken] = value
        dataset["q0"].values[n_taken] = value * (1 + 1j)
    assert dataset.sizes["mc_point"] == 16
    trimmed = dh.trim_dataset_v2(dataset, len(values))

    assert trimmed.sizes["mc_point"] == 11
    np.testing.assert_array_equal(trimmed["x0"].values, values)
    np.testing.assert_array_equal(trimmed["q0"].values, values * (1 + 1j))
    assert trimmed["x0"].attrs["units"] == "s"
    assert trimmed["q0"].attrs["acq_protocol"] == "SSBIntegrationComplex"
    assert not np.isnan(trimmed["q0"].values).any()


def test_dataset_v2_skeleton_from_settables_setpoints_and_one_acquisition():
    xpar = ManualParameter("x", unit="m", label="X position")
    ypar = _FakeSettable("amp", "Amplitude", "V", batched=True, batch_size=4)
    setpoints = [np.array([0.0, 1.0, 2.0, 3.0]), np.array([5.0, 6.0, 7.0, 8.0])]
    acquisition = xr.Dataset(
        {
            "q0.ro": _binned_channel([1 + 1j, 2 + 2j], "acq_index_q0.ro"),
            1: _trace_channel(3, "trace_index_1", "acq_index_1"),
            "q2.ro": _binned_channel(np.array([0, 1, 1]), "acq_index_q2.ro"),
        }
    )

    frame = dh.initialize_dataset_v2(
        [xpar, ypar], setpoints, experiment_attrs={"name": "my_experiment"}
    )
    dataset = dh.add_channels_v2(frame, acquisition)

    # Shape: one shared sweep dimension, and the channels keep their own dimensions.
    # The trace channel has one trace per point, so it has no acquisition index.
    assert dict(dataset.sizes) == {
        "mc_point": 4,
        "acq_index_q0.ro": 2,
        "trace_index_1": 3,
        "acq_index_q2.ro": 3,
    }
    assert dataset["q0.ro"].dims == ("mc_point", "acq_index_q0.ro")
    assert dataset["1"].dims == ("mc_point", "trace_index_1")
    assert dataset["q2.ro"].dims == ("mc_point", "acq_index_q2.ro")
    assert "dim_0" not in dataset.sizes
    # Labels: settables with their units, names and batch size, then the experiment.
    assert set(dataset.coords) == {
        "x0",
        "x1",
        "acq_index_q0.ro",
        "trace_index_1",
        "acq_index_q2.ro",
    }
    assert dataset["x0"].attrs == {
        "name": "x",
        "long_name": "X position",
        "units": "m",
        "batched": False,
    }
    assert dataset["x1"].attrs == {
        "name": "amp",
        "long_name": "Amplitude",
        "units": "V",
        "batched": True,
        "batch_size": 4,
    }
    assert TUID.is_valid(dataset.attrs["tuid"])
    assert dataset.attrs["name"] == "my_experiment"
    # Empty: the settables hold their setpoints and every channel holds only NaN.
    np.testing.assert_array_equal(dataset["x0"].values, setpoints[0])
    np.testing.assert_array_equal(dataset["x1"].values, setpoints[1])
    for name in dataset.data_vars:
        assert np.isnan(dataset[name].values).all(), name
    assert dataset["q0.ro"].dtype == np.complex128
    assert dataset["q2.ro"].dtype == np.float64
    assert "mc_point" not in dataset.variables


# Dataset v2 filling: write_acquisition_v2. An iterative acquisition is the data of one
# point and keeps its own dimensions. A batched acquisition holds one value per point
# of the batch in every channel, so the channel is flattened in row-major order. This
# is also what the legacy conversion does with the data of a batched gettable.


def _one_point_acquisition(value, name="q0"):
    return xr.Dataset({name: _binned_channel([value], f"acq_index_{name}")})


def test_write_acquisition_v2_iterative_adds_the_channels_and_writes_the_point():
    frame = _v2_frame(n_points=3)

    dataset = dh.write_acquisition_v2(
        frame,
        [_one_point_acquisition(1 + 2j)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    # One acquisition per point: no acquisition index dimension, as when batched.
    assert dataset["q0"].dims == ("mc_point",)
    assert dataset["q0"].attrs["acq_protocol"] == "SSBIntegrationComplex"
    assert dataset["q0"].values[0] == 1 + 2j
    assert np.isnan(dataset["q0"].values[1:]).all()
    # Adding the channels makes a new dataset, the given one is not changed.
    assert not frame.data_vars


def test_write_acquisition_v2_iterative_writes_later_points_in_place():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=3),
        [_one_point_acquisition(1j)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    returned = dh.write_acquisition_v2(
        dataset,
        [_one_point_acquisition(2j)],
        first_point=1,
        n_points=1,
        batched=False,
    )

    assert returned is dataset
    np.testing.assert_array_equal(dataset["q0"].values[:2], [1j, 2j])
    assert np.isnan(dataset["q0"].values[2]).all()


def test_write_acquisition_v2_iterative_keeps_a_trace_with_its_time_axis():
    acquisition = xr.Dataset({"trace": _trace_channel(4, "trace_index", "acq_index")})

    # The channels are added by the first write, also when it is not the first point.
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2), [acquisition], first_point=1, n_points=1, batched=False
    )

    # One trace per point: the acquisition index dimension of length 1 is left out.
    assert dataset["trace"].dims == ("mc_point", "trace_index")
    np.testing.assert_array_equal(dataset["trace"].values[1], np.ones(4))
    assert np.isnan(dataset["trace"].values[0]).all()
    np.testing.assert_allclose(
        dataset["trace_index"].values, 2e-9 + np.arange(4) * 1e-9
    )


def test_write_acquisition_v2_iterative_rejects_more_than_one_point():
    frame = _v2_frame(n_points=3)

    with pytest.raises(ValueError, match="one point"):
        dh.write_acquisition_v2(
            frame,
            [_one_point_acquisition(1j)],
            first_point=0,
            n_points=2,
            batched=False,
        )

    assert not frame.data_vars


def test_write_acquisition_v2_batched_gives_one_value_per_point():
    values = (1 + 1j) * np.arange(6)
    first = xr.Dataset({"q0": _binned_channel(values[:4], "acq_index_q0")})
    second = xr.Dataset({"q0": _binned_channel(values[4:], "acq_index_q0")})

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=6), [first], first_point=0, n_points=4, batched=True
    )
    dh.write_acquisition_v2(dataset, [second], first_point=4, n_points=2, batched=True)

    assert dataset["q0"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["q0"].values, values)
    assert dataset["q0"].attrs["acq_protocol"] == "SSBIntegrationComplex"
    assert set(dataset.sizes) == {"mc_point"}


def test_write_acquisition_v2_batched_flattens_two_dimensions_in_row_major_order():
    # Like a readout calibration in append mode: 3 repetitions of 2 acquisitions make
    # 6 points, and the acquisition index changes fastest.
    channel = xr.DataArray(
        np.arange(6).reshape(3, 2) * (1 + 0j),
        dims=["repetition", "acq_index_q0"],
        attrs={"acq_protocol": "SSBIntegrationComplex"},
    )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=6),
        [xr.Dataset({"q0": channel})],
        first_point=0,
        n_points=6,
        batched=True,
    )

    assert dataset["q0"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["q0"].values, np.arange(6))


def test_write_acquisition_v2_batched_stores_a_coordinate_of_a_flattened_dimension():
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1j, 2j, 3j], "acq_index_q0")},
        coords={"freq": ("acq_index_q0", [100.0, 200.0, 300.0])},
    )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=3), [acquisition], first_point=0, n_points=3, batched=True
    )

    # The index of the flattened dimension is gone, but freq has a value per point.
    assert set(dataset.variables) == {"x0", "q0", "freq"}
    assert dataset["freq"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["freq"].values, [100.0, 200.0, 300.0])


def test_write_acquisition_v2_batched_coordinates_land_at_the_points_of_their_batch():
    def batch(values, freqs):
        return xr.Dataset(
            {"q0": _binned_channel(values, "acq_index_q0")},
            coords={"freq": ("acq_index_q0", freqs)},
        )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=5),
        [batch([1j, 2j, 3j], [10.0, 20.0, 30.0])],
        first_point=0,
        n_points=3,
        batched=True,
    )
    dh.write_acquisition_v2(
        dataset,
        [batch([4j, 5j], [40.0, 50.0])],
        first_point=3,
        n_points=2,
        batched=True,
    )

    np.testing.assert_array_equal(dataset["q0"].values, [1j, 2j, 3j, 4j, 5j])
    np.testing.assert_array_equal(dataset["freq"].values, [10, 20, 30, 40, 50])


def test_write_acquisition_v2_batched_coordinate_on_one_dimension_follows_the_flatten():
    # 3 repetitions of 2 acquisitions. The coordinate has one value per acquisition
    # index, so it repeats for every repetition, in the order of the flattened points.
    channel = xr.DataArray(
        np.arange(6).reshape(3, 2) * (1 + 0j),
        dims=["repetition", "acq_index_q0"],
        attrs={"acq_protocol": "SSBIntegrationComplex"},
    )
    acquisition = xr.Dataset(
        {"q0": channel}, coords={"phase": ("acq_index_q0", [0.0, 1.5])}
    )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=6), [acquisition], first_point=0, n_points=6, batched=True
    )

    np.testing.assert_array_equal(dataset["phase"].values, [0, 1.5, 0, 1.5, 0, 1.5])


def test_write_acquisition_v2_batched_rejects_a_coordinate_no_channel_can_flatten():
    frame = _v2_frame(n_points=3)
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1j, 2j, 3j], "acq_index_q0")},
        coords={"info": ("other_dim", [1.0, 2.0])},
    )

    with pytest.raises(
        ValueError, match="Coordinate 'info' cannot be stored per point"
    ):
        dh.write_acquisition_v2(
            frame, [acquisition], first_point=0, n_points=3, batched=True
        )

    assert not frame.data_vars


def test_write_acquisition_v2_batched_rejects_a_channel_with_another_number_of_values():
    frame = _v2_frame(n_points=6)
    acquisition = xr.Dataset(
        {"q0": _binned_channel(np.zeros(5, dtype=complex), "acq_index_q0")}
    )

    with pytest.raises(ValueError, match=r"'q0'.*5 values.*4 points"):
        dh.write_acquisition_v2(
            frame, [acquisition], first_point=0, n_points=4, batched=True
        )

    assert not frame.data_vars


def test_write_acquisition_v2_merges_the_channels_of_several_gettables_in_order():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [_one_point_acquisition(1j, "q1"), _one_point_acquisition(2j, "q0")],
        first_point=0,
        n_points=1,
        batched=False,
    )

    assert list(dataset.data_vars) == ["q1", "q0"]
    assert dataset["q1"].values[0] == 1j
    assert dataset["q0"].values[0] == 2j


def test_write_acquisition_v2_rejects_two_gettables_with_the_same_channel():
    frame = _v2_frame(n_points=2)

    with pytest.raises(ValueError, match=r"Channel 'q0'.*gettables 1 and 2"):
        dh.write_acquisition_v2(
            frame,
            [_one_point_acquisition(1j), _one_point_acquisition(2j)],
            first_point=0,
            n_points=1,
            batched=False,
        )

    assert not frame.data_vars


def test_write_acquisition_v2_turns_integer_channel_names_into_text(tmp_path):
    acquisition = xr.Dataset(
        {
            0: _binned_channel([1j], "acq_index_0"),
            "q1": _binned_channel([2j], "acq_index_q1"),
        }
    )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2), [acquisition], first_point=0, n_points=1, batched=False
    )

    assert list(dataset.data_vars) == ["0", "q1"]
    assert dataset["0"].attrs["acq_channel"] == 0
    assert "acq_channel" not in dataset["q1"].attrs
    # The data can be saved and loaded only because the names are text.
    path = tmp_path / "dataset.hdf5"
    dh.write_dataset(path, dataset)
    loaded = dh.load_dataset_from_path(path)
    assert list(loaded.data_vars) == ["0", "q1"]
    assert loaded["0"].attrs["acq_channel"] == 0


def test_write_acquisition_v2_rejects_integer_and_text_names_that_become_equal():
    acquisition = xr.Dataset(
        {
            0: _binned_channel([1j], "acq_index_0"),
            "0": _binned_channel([2j], "acq_index_text"),
        }
    )

    with pytest.raises(ValueError, match="same name"):
        dh.write_acquisition_v2(
            _v2_frame(n_points=2),
            [acquisition],
            first_point=0,
            n_points=1,
            batched=False,
        )


@pytest.mark.parametrize(
    "acquisition", [3.0, np.array([1.0, 2.0]), (np.array([1.0]), np.array([2.0]))]
)
def test_write_acquisition_v2_rejects_a_gettable_that_does_not_return_a_dataset(
    acquisition,
):
    frame = _v2_frame(n_points=2)

    with pytest.raises(
        TypeError, match=r"Gettable 2.*xarray\.Dataset.*return_xarray=True"
    ):
        dh.write_acquisition_v2(
            frame,
            [_one_point_acquisition(1j), acquisition],
            first_point=0,
            n_points=1,
            batched=False,
        )

    assert not frame.data_vars


def test_write_acquisition_v2_soft_average_weights_the_old_and_new_values():
    dataset = _v2_frame(n_points=1)

    for loop_count, value in enumerate([2 + 2j, 4 + 4j, 6 + 6j]):
        dataset = dh.write_acquisition_v2(
            dataset,
            [_one_point_acquisition(value)],
            first_point=0,
            n_points=1,
            batched=False,
            loop_count=loop_count,
        )

    np.testing.assert_allclose(dataset["q0"].values, [4 + 4j])


def test_write_acquisition_v2_soft_average_takes_the_new_value_where_the_old_is_nan():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [_one_point_acquisition(1j)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    # The second point has not been measured in the first loop, for example because
    # that loop was interrupted.
    dh.write_acquisition_v2(
        dataset,
        [_one_point_acquisition(4j)],
        first_point=1,
        n_points=1,
        batched=False,
        loop_count=1,
    )

    np.testing.assert_array_equal(dataset["q0"].values, [1j, 4j])


@pytest.mark.parametrize(("first_point", "n_points"), [(2, 2), (-1, 1), (3, 1), (0, 0)])
def test_write_acquisition_v2_rejects_points_outside_the_dataset(first_point, n_points):
    frame = _v2_frame(n_points=3)
    acquisition = xr.Dataset(
        {"q0": _binned_channel(np.zeros(n_points, dtype=complex), "acq_index_q0")}
    )

    with pytest.raises(ValueError, match="do not fit"):
        dh.write_acquisition_v2(
            frame,
            [acquisition],
            first_point=first_point,
            n_points=n_points,
            batched=True,
        )

    assert not frame.data_vars


@pytest.mark.parametrize("batched", [False, True])
def test_write_acquisition_v2_does_not_change_or_share_the_acquisition(batched):
    acquisition = _one_point_acquisition(1 + 1j)
    before = acquisition.copy(deep=True)

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [acquisition],
        first_point=0,
        n_points=1,
        batched=batched,
    )
    # Changing the dataset afterwards, its values and its attributes, must not reach
    # the acquisition.
    dataset["q0"].values[0, ...] = 99
    dataset["q0"].attrs["acq_protocol"] = "changed"

    xr.testing.assert_identical(acquisition, before)
    assert acquisition["q0"].attrs["acq_protocol"] == "SSBIntegrationComplex"


def test_write_acquisition_v2_rejects_channels_that_differ_from_the_first_write():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [_one_point_acquisition(1j)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    with pytest.raises(ValueError, match=r"'q1'.*'q0'"):
        dh.write_acquisition_v2(
            dataset,
            [_one_point_acquisition(2j, "q1")],
            first_point=1,
            n_points=1,
            batched=False,
        )

    assert np.isnan(dataset["q0"].values[1]).all()


def test_write_acquisition_v2_rejects_other_dimensions_than_the_first_write():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [_one_point_acquisition(1j)],
        first_point=0,
        n_points=1,
        batched=False,
    )
    longer = xr.Dataset({"q0": _binned_channel([1j, 2j], "acq_index_q0")})

    with pytest.raises(ValueError, match="'q0'.*dimensions"):
        dh.write_acquisition_v2(
            dataset, [longer], first_point=1, n_points=1, batched=False
        )

    assert np.isnan(dataset["q0"].values[1]).all()


@pytest.mark.parametrize(("first", "later"), [(2, 1), (1, 2)])
def test_write_acquisition_v2_says_that_different_numbers_of_acquisitions_per_point_are_not_supported(  # noqa: E501
    first, later
):
    def acquisition(n_acquisitions):
        values = np.arange(n_acquisitions) * 1j
        return xr.Dataset({"q0": _binned_channel(values, "acq_index_q0")})

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [acquisition(first)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    with pytest.raises(
        ValueError,
        match=r"Points with different numbers of acquisitions are not supported yet",
    ):
        dh.write_acquisition_v2(
            dataset, [acquisition(later)], first_point=1, n_points=1, batched=False
        )


def test_write_acquisition_v2_keeps_the_old_message_for_another_trace_length():
    first = xr.Dataset({"q0": _trace_channel(5, "trace_index_q0", "acq_index_q0")})
    later = xr.Dataset({"q0": _trace_channel(6, "trace_index_q0", "acq_index_q0")})
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2), [first], first_point=0, n_points=1, batched=False
    )

    with pytest.raises(ValueError, match="'q0'.*dimensions") as error:
        dh.write_acquisition_v2(
            dataset, [later], first_point=1, n_points=1, batched=False
        )

    assert "not supported yet" not in str(error.value)


def _acquisition_with_freq(value, freq=None):
    # An acquisition on channel q0, optionally with the coordinate freq on acq_index.
    channel = _binned_channel([value], "acq_index_q0")
    if freq is not None:
        channel = channel.assign_coords(freq=("acq_index_q0", [freq]))
    return xr.Dataset({"q0": channel})


def _write_freq_point(dataset, value, freq, first_point, **kwargs):
    return dh.write_acquisition_v2(
        dataset,
        [_acquisition_with_freq(value, freq=freq)],
        first_point=first_point,
        n_points=1,
        batched=kwargs.pop("batched", False),
        **kwargs,
    )


def test_write_acquisition_v2_stores_a_coordinate_per_point():
    dataset = _write_freq_point(_v2_frame(n_points=3), 1j, 100, first_point=0)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _write_freq_point(dataset, 2j, 200, first_point=1)

    np.testing.assert_array_equal(dataset["q0"].values[:2], [1j, 2j])
    # Every point has its own value of freq, one number per point (the length-1
    # acquisition index is left out). The third point is not measured yet.
    assert dataset["freq"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["freq"].values[:2], [100, 200])
    assert np.isnan(dataset["freq"].values[2])


def test_write_acquisition_v2_warns_when_a_later_acquisition_has_a_new_coordinate():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [_acquisition_with_freq(1j)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    with pytest.warns(UserWarning, match=r"coordinates \['freq'\] .* not stored"):
        _write_freq_point(dataset, 2j, 200, first_point=1)

    np.testing.assert_array_equal(dataset["q0"].values[:2], [1j, 2j])
    assert "freq" not in dataset.coords


def test_write_acquisition_v2_leaves_nan_for_a_coordinate_that_a_later_one_lacks():
    dataset = _write_freq_point(_v2_frame(n_points=2), 1j, 100, first_point=0)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        dh.write_acquisition_v2(
            dataset,
            [_acquisition_with_freq(2j)],
            first_point=1,
            n_points=1,
            batched=False,
        )

    np.testing.assert_array_equal(dataset["q0"].values[:2], [1j, 2j])
    assert dataset["freq"].values[0] == 100
    assert np.isnan(dataset["freq"].values[1])


@pytest.mark.parametrize("freq", [None, 100])
def test_write_acquisition_v2_does_not_warn_when_the_coordinates_are_the_same(freq):
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [_acquisition_with_freq(1j, freq=freq)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        dh.write_acquisition_v2(
            dataset,
            [_acquisition_with_freq(2j, freq=freq)],
            first_point=1,
            n_points=1,
            batched=False,
        )

    np.testing.assert_array_equal(dataset["q0"].values[:2], [1j, 2j])
    if freq is not None:
        np.testing.assert_array_equal(dataset["freq"].values[:2], [100, 100])


def test_write_acquisition_v2_rejects_a_coordinate_with_other_dimensions():
    # Two acquisitions per point, so acq_index_q0 stays and freq is stored along it.
    first = xr.Dataset(
        {"q0": _binned_channel([1j, 2j], "acq_index_q0")},
        coords={"freq": ("acq_index_q0", [100, 101])},
    )
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2), [first], first_point=0, n_points=1, batched=False
    )
    # A later acquisition gives freq without dimensions. The first one had acq_index_q0.
    later = xr.Dataset(
        {"q0": _binned_channel([3j, 4j], "acq_index_q0")}, coords={"freq": 200.0}
    )

    with pytest.raises(ValueError, match=r"Coordinate 'freq'.*dimensions"):
        dh.write_acquisition_v2(
            dataset, [later], first_point=1, n_points=1, batched=False
        )

    assert np.isnan(dataset["q0"].values[1]).all()
    assert np.isnan(dataset["freq"].values[1]).all()


def test_write_acquisition_v2_takes_a_scalar_coordinate_for_one_acquisition():
    # With one acquisition per point, the length-1 acquisition index is left out, so a
    # coordinate along it and one without dimensions are both one value per point.
    dataset = _write_freq_point(_v2_frame(n_points=2), 1j, 100, first_point=0)
    later = xr.Dataset(
        {"q0": _binned_channel([2j], "acq_index_q0")}, coords={"freq": 200.0}
    )

    dh.write_acquisition_v2(dataset, [later], first_point=1, n_points=1, batched=False)

    np.testing.assert_array_equal(dataset["freq"].values, [100, 200])


def test_write_acquisition_v2_batched_coordinate_follows_the_order_of_the_channel():
    # The coordinate lists its dimensions in the other order than the channel does.
    channel = xr.DataArray(
        np.arange(6).reshape(3, 2) * (1 + 0j),
        dims=["repetition", "acq_index_q0"],
        attrs={"acq_protocol": "SSBIntegrationComplex"},
    )
    grid = np.array([[0.0, 1.0, 2.0], [10.0, 11.0, 12.0]])  # acq_index, repetition
    acquisition = xr.Dataset(
        {"q0": channel}, coords={"grid": (("acq_index_q0", "repetition"), grid)}
    )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=6), [acquisition], first_point=0, n_points=6, batched=True
    )

    # Point k is the row-major flatten of the channel: repetition changes slowest.
    np.testing.assert_array_equal(dataset["grid"].values, grid.T.reshape(-1))


@pytest.mark.parametrize("batched", [False, True])
def test_write_acquisition_v2_rejects_a_name_that_the_dataset_already_has(batched):
    frame = _v2_frame(n_points=1)
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1j], "acq_index_q0")},
        coords={"x0": ("acq_index_q0", [5.0])},
    )

    with pytest.raises(ValueError, match="names that the dataset already has"):
        dh.write_acquisition_v2(
            frame, [acquisition], first_point=0, n_points=1, batched=batched
        )

    # The settable x0 is not replaced by the coordinate of the acquisition.
    assert frame["x0"].dims == ("mc_point",)
    assert not frame.data_vars


def test_write_acquisition_v2_rejects_a_later_coordinate_named_like_a_settable():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=3),
        [_one_point_acquisition(1j)],
        first_point=0,
        n_points=1,
        batched=False,
    )
    later = xr.Dataset(
        {"q0": _binned_channel([2j], "acq_index_q0")}, coords={"x0": 0.123}
    )

    with pytest.raises(ValueError, match=r"Coordinate 'x0'.*settable"):
        dh.write_acquisition_v2(
            dataset, [later], first_point=1, n_points=1, batched=False
        )

    # The setpoints are not replaced and the point is not written.
    np.testing.assert_array_equal(dataset["x0"].values, [0.0, 1.0, 2.0])
    assert np.isnan(dataset["q0"].values[1]).all()


def test_write_acquisition_v2_warns_when_an_index_coordinate_has_another_value():
    # The index of a dimension is stored once, so another time axis cannot be stored.
    first = xr.Dataset({"trace": _trace_channel(3, "trace_index", "acq_index")})
    later_axis = 3e-9 + np.arange(3) * 1e-9
    later = xr.Dataset(
        {
            "trace": _trace_channel(3, "trace_index", "acq_index").assign_coords(
                trace_index=later_axis
            )
        }
    )
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2), [first], first_point=0, n_points=1, batched=False
    )

    with pytest.warns(UserWarning, match=r"coordinates \['trace_index'\] .* differ"):
        dh.write_acquisition_v2(
            dataset, [later], first_point=1, n_points=1, batched=False
        )

    # The data is written, the axis of the first write is kept.
    assert not np.isnan(dataset["trace"].values[1]).any()
    np.testing.assert_allclose(
        dataset["trace_index"].values, 2e-9 + np.arange(3) * 1e-9
    )


def test_write_acquisition_v2_soft_average_overwrites_a_coordinate_and_averages_data():
    dataset = _write_freq_point(_v2_frame(n_points=1), 1j, 100, first_point=0)

    _write_freq_point(dataset, 3j, 200, first_point=0, loop_count=1)

    assert dataset["q0"].values[0] == 2j
    assert dataset["freq"].values[0] == 200


def test_write_acquisition_v2_batched_stores_a_coordinate_that_changes_per_batch():
    dataset = _write_freq_point(
        _v2_frame(n_points=4), 1j, 100, first_point=0, batched=True
    )

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _write_freq_point(dataset, 2j, 200, first_point=1, batched=True)

    assert dataset["freq"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["freq"].values[:2], [100, 200])
    assert np.isnan(dataset["freq"].values[2:]).all()


def test_write_acquisition_v2_batched_gettables_may_share_a_dimension_name():
    # The dimensions are flattened away, so they can have another size in each gettable.
    first = xr.Dataset(
        {
            "a": xr.DataArray(
                np.arange(6) * (1 + 0j),
                dims=["repetition"],
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        }
    )
    second = xr.Dataset(
        {
            "b": xr.DataArray(
                np.arange(6).reshape(3, 2) * (1 + 0j),
                dims=["repetition", "acq_index_b"],
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        }
    )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=6), [first, second], first_point=0, n_points=6, batched=True
    )

    assert list(dataset.data_vars) == ["a", "b"]
    np.testing.assert_array_equal(dataset["a"].values, np.arange(6))
    np.testing.assert_array_equal(dataset["b"].values, np.arange(6))


@pytest.mark.parametrize("acquisitions", [[], [xr.Dataset()]])
def test_write_acquisition_v2_rejects_acquisitions_without_channels(acquisitions):
    frame = _v2_frame(n_points=2)

    with pytest.raises(ValueError, match="no channels"):
        dh.write_acquisition_v2(
            frame, acquisitions, first_point=0, n_points=1, batched=False
        )

    assert not frame.data_vars


@pytest.mark.parametrize(
    ("first_shape", "second_shape"), [((2, 3), (3, 2)), ((2, 2), (2, 2))]
)
def test_write_acquisition_v2_rejects_dimensions_in_another_order_without_writing(
    first_shape, second_shape
):
    def acquisition(value, dims, shape):
        channel_b = xr.DataArray(np.zeros(shape, dtype=complex), dims=dims)
        return xr.Dataset(
            {"a": _binned_channel([value], "acq_index_a"), "b": channel_b}
        )

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [acquisition(1j, ("p", "q"), first_shape)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    with pytest.raises(ValueError, match=r"'b'.*dimensions"):
        dh.write_acquisition_v2(
            dataset,
            [acquisition(9j, ("q", "p"), second_shape)],
            first_point=1,
            n_points=1,
            batched=False,
        )

    # The channel "a" that comes before "b" is not written either.
    assert np.isnan(dataset["a"].values[1]).all()


def test_write_acquisition_v2_rejects_complex_values_for_a_real_channel():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [xr.Dataset({"q0": _binned_channel(np.array([1.0]), "acq_index_q0")})],
        first_point=0,
        n_points=1,
        batched=False,
    )

    with pytest.raises(ValueError, match=r"'q0'.*complex.*real"):
        dh.write_acquisition_v2(
            dataset,
            [_one_point_acquisition(2 + 3j)],
            first_point=1,
            n_points=1,
            batched=False,
        )

    assert np.isnan(dataset["q0"].values[1]).all()


def test_write_acquisition_v2_accepts_real_values_for_a_complex_channel():
    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2),
        [_one_point_acquisition(1j)],
        first_point=0,
        n_points=1,
        batched=False,
    )

    dh.write_acquisition_v2(
        dataset,
        [xr.Dataset({"q0": _binned_channel(np.array([2.0]), "acq_index_q0")})],
        first_point=1,
        n_points=1,
        batched=False,
    )

    np.testing.assert_array_equal(dataset["q0"].values, [1j, 2])


@pytest.mark.parametrize(
    "dtype", [np.float32, np.int8, np.uint8, np.int64, np.bool_, np.complex64]
)
def test_write_acquisition_v2_channel_types_that_hold_the_values(dtype):
    values = np.array([1, 1], dtype=dtype)
    acquisition = xr.Dataset({"q0": _binned_channel(values, "acq_index_q0")})

    dataset = dh.write_acquisition_v2(
        _v2_frame(n_points=2), [acquisition], first_point=0, n_points=2, batched=True
    )

    assert dataset["q0"].dtype.kind in "fc"
    np.testing.assert_array_equal(dataset["q0"].values, [1, 1])


def _tag_frame(n_points=4):
    tau = ManualParameter("tau", unit="s")
    tau.batched = True
    return dh.initialize_dataset_v2([tau], [np.arange(n_points, dtype=float)])


def _tagged_acquisition(taus, values, quadrature):
    return xr.Dataset(
        {"q0": _binned_channel(values, "acq_index_q0")},
        coords={
            "tau": ("acq_index_q0", taus),
            "quadrature": ("acq_index_q0", quadrature),
        },
    )


def _grouped_acquisition(taus=(0, 0, 1, 1, 2, 2, 3, 3)):
    values = np.arange(1, len(taus) + 1)
    quadrature = np.arange(len(taus)) % 2
    return _tagged_acquisition(list(taus), values, quadrature)


def test_batch_points_to_write_one_value_per_point():
    frame = _tag_frame(n_points=4)
    setpoints = frame["x0"].values
    acquisition = xr.Dataset(
        {"q0": _binned_channel([1, 2, 3, 4], "acq_index_q0")},
        coords={"tau": ("acq_index_q0", 10 * setpoints)},
    )

    count = dh.batch_points_to_write(frame, [acquisition], 0, 4, points_left=4)
    written = dh.write_acquisition_v2(
        frame, [acquisition], first_point=0, n_points=4, batched=True
    )

    assert count == 4
    np.testing.assert_array_equal(written["tau"].values, 10 * setpoints)
    np.testing.assert_array_equal(written["q0"].values, [1, 2, 3, 4])


def test_batch_points_to_write_accepts_the_points_left_in_the_group():
    frame = _tag_frame(n_points=6)
    six = xr.Dataset({"q0": _binned_channel(np.zeros(6), "acq_index_q0")})
    four = xr.Dataset({"q0": _binned_channel(np.zeros(4), "acq_index_q0")})

    assert dh.batch_points_to_write(frame, [six], 0, 4, points_left=6) == 6
    assert dh.batch_points_to_write(frame, [four], 2, 3, points_left=4) == 4


def test_batch_points_to_write_does_not_accept_more_than_the_points_left_in_the_group():
    frame = _tag_frame(n_points=10)
    acquisition = xr.Dataset({"q0": _binned_channel(np.zeros(10), "acq_index_q0")})

    with pytest.raises(ValueError, match="Tag your values"):
        dh.batch_points_to_write(frame, [acquisition], 0, 5, points_left=5)


def test_batch_points_to_write_asks_for_tags_for_another_number():
    frame = _tag_frame(n_points=6)
    acquisition = xr.Dataset({"q0": _binned_channel(np.zeros(5), "acq_index_q0")})

    with pytest.raises(ValueError, match=r"'q0'.*5 values.*4 points") as error:
        dh.batch_points_to_write(frame, [acquisition], 0, 4, points_left=6)

    assert "Tag your values" in str(error.value)


def test_batch_points_to_write_needs_acquisitions_that_are_datasets():
    with pytest.raises(TypeError, match=r"Gettable 1.*ndarray.*xarray\.Dataset"):
        dh.batch_points_to_write(_tag_frame(), [np.arange(4.0)], 0, 4, points_left=4)


def test_batch_points_to_write_accepts_a_one_shot_iterable_of_acquisitions():
    frame = _tag_frame(n_points=6)
    acquisition = xr.Dataset({"q0": _binned_channel(np.zeros(5), "acq_index_q0")})

    with pytest.raises(ValueError, match="Tag your values"):
        dh.batch_points_to_write(frame, (a for a in [acquisition]), 0, 4, points_left=6)


def test_batch_points_to_write_treats_a_dataset_without_batched_settables_as_untagged():
    acquisition = xr.Dataset({"q0": _binned_channel(np.zeros(8), "acq_index_q0")})

    with pytest.raises(ValueError, match="Tag your values"):
        dh.batch_points_to_write(_v2_frame(n_points=4), [acquisition], 0, 4, 4)


def test_write_acquisition_v2_groups_the_acquisitions_by_their_tag():
    dataset = dh.write_acquisition_v2(
        _tag_frame(),
        [_grouped_acquisition()],
        first_point=0,
        n_points=4,
        batched=True,
    )

    assert dataset["q0"].dims == ("mc_point", "acq_index_q0")
    assert dataset["q0"].shape == (4, 2)
    np.testing.assert_array_equal(
        dataset["q0"].values, [[1, 2], [3, 4], [5, 6], [7, 8]]
    )
    assert dataset["quadrature"].dims == ("mc_point", "acq_index_q0")
    np.testing.assert_array_equal(dataset["quadrature"].values, [[0, 1]] * 4)
    assert dataset["tau"].dims == ("mc_point", "acq_index_q0")
    np.testing.assert_array_equal(
        dataset["tau"].values, np.repeat(np.arange(4.0), 2).reshape(4, 2)
    )
    np.testing.assert_array_equal(dataset["acq_index_q0"].values, [0, 1])
    assert dataset["acq_index_q0"].dtype.kind == "i"


def test_write_acquisition_v2_puts_a_value_at_the_point_of_its_tag():
    dataset = dh.write_acquisition_v2(
        _tag_frame(),
        [_grouped_acquisition(taus=[3, 0, 1, 2, 3, 0, 1, 2])],
        first_point=0,
        n_points=4,
        batched=True,
    )

    np.testing.assert_array_equal(
        dataset["q0"].values, [[2, 6], [3, 7], [4, 8], [1, 5]]
    )


def test_write_acquisition_v2_grouped_batch_equals_the_iterative_writes():
    taus = [0, 0, 1, 1, 2, 2, 3, 3]
    values = np.arange(1, 9)
    quadrature = [0, 1] * 4
    grouped = dh.write_acquisition_v2(
        _tag_frame(),
        [_tagged_acquisition(taus, values, quadrature)],
        first_point=0,
        n_points=4,
        batched=True,
    )
    iterative = _tag_frame()
    for point in range(4):
        piece = slice(2 * point, 2 * point + 2)
        iterative = dh.write_acquisition_v2(
            iterative,
            [_tagged_acquisition(taus[piece], values[piece], quadrature[piece])],
            first_point=point,
            n_points=1,
            batched=False,
        )

    assert grouped.equals(iterative)


def test_write_acquisition_v2_grouped_batches_at_an_offset_fill_the_dataset():
    frame = _tag_frame(n_points=4)
    first = _grouped_acquisition(taus=[0, 0, 1, 1])
    second = _grouped_acquisition(taus=[2, 2, 3, 3])

    dataset = dh.write_acquisition_v2(
        frame, [first], first_point=0, n_points=2, batched=True
    )
    dataset = dh.write_acquisition_v2(
        dataset, [second], first_point=2, n_points=2, batched=True
    )

    np.testing.assert_array_equal(
        dataset["q0"].values, [[1, 2], [3, 4], [1, 2], [3, 4]]
    )


def test_batch_points_to_write_rejects_partly_tagged_channels():
    tagged = _grouped_acquisition()
    untagged = xr.Dataset({"q1": _binned_channel(np.zeros(8), "acq_index_q1")})

    with pytest.raises(ValueError, match="(?i)tag"):
        dh.batch_points_to_write(_tag_frame(), [tagged, untagged], 0, 4, 4)


def test_batch_points_to_write_rejects_a_channel_that_has_only_some_of_the_tags():
    tau = ManualParameter("tau", unit="s")
    tau.batched = True
    amp = ManualParameter("amp", unit="V")
    amp.batched = True
    frame = dh.initialize_dataset_v2([tau, amp], [np.arange(4.0), np.arange(4.0)])

    with pytest.raises(ValueError, match="(?i)tag"):
        dh.batch_points_to_write(frame, [_grouped_acquisition()], 0, 4, 4)


def test_write_acquisition_v2_rejects_a_tag_that_matches_no_setpoint():
    acquisition = _grouped_acquisition(taus=[0, 0, 1, 1, 2, 2, 7.0, 7.0])

    with pytest.raises(ValueError, match="7"):
        dh.write_acquisition_v2(
            _tag_frame(), [acquisition], first_point=0, n_points=4, batched=True
        )


def test_write_acquisition_v2_lists_all_the_tags_that_match_no_setpoint():
    acquisition = _grouped_acquisition(taus=[9.0, 0, 1, 1, 2, 2, 7.0, 7.0, 9.0])

    with pytest.raises(ValueError, match=r"\[7\.0, 9\.0\].*match no setpoint"):
        dh.write_acquisition_v2(
            _tag_frame(), [acquisition], first_point=0, n_points=4, batched=True
        )


def test_write_acquisition_v2_shortens_a_long_list_of_tags_that_match_no_setpoint():
    acquisition = _grouped_acquisition(taus=[0, 1, 2, 3, *range(10, 30)])

    with pytest.raises(ValueError, match=r"\[10, 11.*, \.\.\.\].*match no setpoint"):
        dh.write_acquisition_v2(
            _tag_frame(), [acquisition], first_point=0, n_points=4, batched=True
        )


def test_write_acquisition_v2_rejects_setpoints_that_repeat_within_the_batch():
    tau = ManualParameter("tau", unit="s")
    tau.batched = True
    frame = dh.initialize_dataset_v2([tau], [np.array([0.0, 0.0, 1.0, 1.0])])

    with pytest.raises(ValueError, match="not unique within the batch") as error:
        dh.write_acquisition_v2(
            frame, [_grouped_acquisition()], first_point=0, n_points=4, batched=True
        )

    assert "smaller batch_size" in str(error.value)


def test_write_acquisition_v2_rejects_different_numbers_of_acquisitions_per_tag():
    acquisition = _grouped_acquisition(taus=[0, 0, 1, 2, 3])

    with pytest.raises(
        ValueError,
        match="different numbers of acquisitions per point are not supported",
    ):
        dh.write_acquisition_v2(
            _tag_frame(), [acquisition], first_point=0, n_points=4, batched=True
        )


def test_write_acquisition_v2_rejects_acquisitions_without_values_for_the_batch():
    acquisition = _tagged_acquisition([], np.zeros(0), np.zeros(0))

    with pytest.raises(ValueError, match="no values for the points of the batch"):
        dh.write_acquisition_v2(
            _tag_frame(), [acquisition], first_point=0, n_points=4, batched=True
        )


def _tagged_trace(taus):
    """Give one trace of 3 samples for each tag value, with the tag along the traces."""
    n_traces = len(taus)
    trace = xr.DataArray(
        np.arange(3 * n_traces, dtype=float).reshape(n_traces, 3) * (1 + 0j),
        dims=["acq_index_0", "trace_index_0"],
        coords={"acq_index_0": np.arange(n_traces), "trace_index_0": [0, 1e-9, 2e-9]},
        attrs={"acq_protocol": "Trace"},
    )
    return xr.Dataset({0: trace}, coords={"tau": ("acq_index_0", taus)})


def test_write_acquisition_v2_tagged_batch_with_one_acquisition_equals_iterative():
    traces = _tagged_trace([0.0, 1.0, 2.0, 3.0])
    batched = dh.write_acquisition_v2(
        _tag_frame(), [traces], first_point=0, n_points=4, batched=True
    )
    iterative = _tag_frame()
    for point in range(4):
        iterative = dh.write_acquisition_v2(
            iterative,
            [traces.isel(acq_index_0=[point])],
            first_point=point,
            n_points=1,
            batched=False,
        )

    assert batched["0"].dims == ("mc_point", "trace_index_0")
    assert batched["tau"].dims == ("mc_point",)
    assert "acq_index_0" not in batched.coords
    assert batched.equals(iterative)


def test_write_acquisition_v2_rejects_the_same_tag_on_two_acquisition_dimensions():
    taus = [0, 0, 1, 1, 2, 2, 3, 3]
    first = xr.Dataset(
        {"q0": _binned_channel(np.arange(8), "acq_index_q0")},
        coords={"tau": ("acq_index_q0", taus)},
    )
    second = xr.Dataset(
        {"q1": _binned_channel(np.arange(8), "acq_index_q1")},
        coords={"tau": ("acq_index_q1", taus)},
    )

    with pytest.raises(ValueError, match="more than one acquisition dimension"):
        dh.write_acquisition_v2(
            _tag_frame(), [first, second], first_point=0, n_points=4, batched=True
        )


def test_write_acquisition_v2_rejects_a_coordinate_that_cannot_be_grouped():
    acquisition = _grouped_acquisition().assign_coords(label=3)

    with pytest.raises(ValueError, match="'label'"):
        dh.write_acquisition_v2(
            _tag_frame(), [acquisition], first_point=0, n_points=4, batched=True
        )


def test_write_acquisition_v2_uses_the_name_of_the_settable_for_the_tag():
    frame = _tag_frame()
    frame["x0"].attrs["name"] = "q0.rxy.amp180"
    acquisition = xr.Dataset(
        {"q0": _binned_channel(np.arange(1, 9), "acq_index_q0")},
        coords={"q0.rxy.amp180": ("acq_index_q0", [0, 0, 1, 1, 2, 2, 3, 3])},
    )

    dataset = dh.write_acquisition_v2(
        frame, [acquisition], first_point=0, n_points=4, batched=True
    )

    np.testing.assert_array_equal(
        dataset["q0"].values, [[1, 2], [3, 4], [5, 6], [7, 8]]
    )


def test_write_acquisition_v2_without_group_by_tags_keeps_the_old_error():
    with pytest.raises(ValueError, match=r"8 values.*4 points") as error:
        dh.write_acquisition_v2(
            _tag_frame(),
            [_grouped_acquisition()],
            first_point=0,
            n_points=4,
            batched=True,
            group_by_tags=False,
        )

    assert "Tag your values" not in str(error.value)


def test_to_gridded_dataset(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = "20200504-191556-002-4209ee"
    dset_orig = dh.load_dataset(tuid)
    dset_gridded = dh.to_gridded_dataset(dset_orig)

    assert dset_gridded.attrs["tuid"] == tuid
    assert tuple(dset_gridded.dims) == ("x0", "x1")
    assert tuple(dset_gridded.coords.keys()) == ("x0", "x1")
    assert tuple(dset_gridded.sizes.values()) == (50, 11)
    assert dset_gridded["y0"].dims == ("x0", "x1")
    assert len(dset_gridded["x0"].values) == len(np.unique(dset_orig["x0"]))

    for var in ("x0", "x1", "y0"):
        assert dset_orig[var].attrs == dset_gridded[var].attrs

    y0 = dset_gridded["y0"].values

    indices = [[10, 9], [22, 6], [7, 3], [10, 1], [18, 1], [0, 3]]
    expected = [
        -0.7983563142002691,
        0.1436698700195456,
        0.2493959207434933,
        0.7983563142002691,
        -0.6970549632987115,
        -0.3999999999999999,
    ]

    assert [y0[tuple(idxs)] for idxs in indices] == expected


def _make_flat_2d_dataset(
    n_inner: int,
    n_outer: int,
    *,
    grid_2d: bool = False,
    x0_attrs: dict | None = None,
    x1_attrs: dict | None = None,
) -> xr.Dataset:
    """Create a flat (stacked) 2-D quantify-style dataset for testing."""
    x0_vals = np.tile(np.linspace(-1.0, 1.0, n_inner), n_outer)
    x1_vals = np.repeat(np.linspace(0.0, 1.0, n_outer), n_inner)
    y0_vals = np.sin(x0_vals) * (x1_vals + 1.0)
    attrs: dict = {"tuid": "20260507-000000-000-test01"}
    if grid_2d:
        attrs["grid_2d"] = True
    ds = xr.Dataset(
        {
            "x0": xr.DataArray(x0_vals, dims=["dim_0"], attrs=x0_attrs or {}),
            "x1": xr.DataArray(x1_vals, dims=["dim_0"], attrs=x1_attrs or {}),
            "y0": xr.DataArray(y0_vals, dims=["dim_0"], attrs={"units": "a.u."}),
        },
        attrs=attrs,
    )
    # Promote x0/x1 to coordinates, matching MeasurementControl output convention.
    ds = ds.set_coords(["x0", "x1"])
    return ds


def _v2_grid_dataset(setpoints, extra_dim=False, attrs=None):
    """A dataset v2 with one settable per setpoint array, all points measured.

    Point k measures the value k * (1 + 1j). With ``extra_dim`` every point measures
    two values along ``acq_index_q0``, k and k + 0.5j, with a coordinate ``quad`` per
    point (as ``Measure(coords=...)`` gives). Otherwise there is one value per point,
    written as one batch.
    """
    settables = [
        ManualParameter(name, unit=unit, label=name.upper())
        for name, unit in zip(["a", "f", "t"], ["V", "Hz", "s"])
    ][: len(setpoints)]
    dataset = dh.initialize_dataset_v2(
        settables, setpoints, experiment_attrs=attrs or {"name": "grid"}
    )
    n_points = len(setpoints[0])
    if not extra_dim:
        acquisition = xr.Dataset(
            {"q0": _binned_channel(np.arange(n_points) * (1 + 1j), "acq_index_q0")}
        )
        return dh.write_acquisition_v2(
            dataset, [acquisition], first_point=0, n_points=n_points, batched=True
        )
    for k in range(n_points):
        acquisition = xr.Dataset(
            {"q0": _binned_channel([k, k + 0.5j], "acq_index_q0")},
            coords={"quad": ("acq_index_q0", [0.0, 1.0])},
        )
        dataset = dh.write_acquisition_v2(
            dataset, [acquisition], first_point=k, n_points=1, batched=False
        )
    return dataset


def _grid_2x3():
    """Setpoints of setpoints_grid([[0, 1, 2], [10, 20]]): x0 fast, x1 slow."""
    return [np.tile([0.0, 1.0, 2.0], 2), np.repeat([10.0, 20.0], 3)]


def test_to_gridded_dataset_v2_1d():
    dataset = _v2_grid_dataset([np.array([0.0, 1.0, 2.0])])

    gridded = dh.to_gridded_dataset(dataset)

    assert dict(gridded.sizes) == {"x0": 3}
    assert gridded["q0"].dims == ("x0",)
    np.testing.assert_array_equal(gridded["q0"].values, [0, 1 + 1j, 2 + 2j])
    np.testing.assert_array_equal(gridded["x0"].values, [0.0, 1.0, 2.0])
    assert gridded["x0"].attrs == dataset["x0"].attrs
    assert gridded["q0"].attrs == dataset["q0"].attrs
    assert gridded.attrs == dataset.attrs


@pytest.mark.parametrize("extra_dim", [False, True], ids=["fast_path", "extra_dim"])
def test_to_gridded_dataset_v2_2d(extra_dim):
    dataset = _v2_grid_dataset(_grid_2x3(), extra_dim=extra_dim)

    gridded = dh.to_gridded_dataset(dataset)

    np.testing.assert_array_equal(gridded["x0"].values, [0.0, 1.0, 2.0])
    np.testing.assert_array_equal(gridded["x1"].values, [10.0, 20.0])
    for name in ("x0", "x1", "q0"):
        assert gridded[name].attrs == dataset[name].attrs
    # Point k is at x0 = k % 3, x1 = 10 * (k // 3 + 1).
    if extra_dim:
        assert gridded["q0"].dims == ("x0", "x1", "acq_index_q0")
        np.testing.assert_array_equal(
            gridded["q0"].sel(x0=1.0, x1=20.0).values, [4, 4 + 0.5j]
        )
        assert gridded["quad"].dims == ("x0", "x1", "acq_index_q0")
        np.testing.assert_array_equal(gridded["quad"].values[..., 1], 1.0)
    else:
        assert gridded["q0"].dims == ("x0", "x1")
        np.testing.assert_array_equal(
            gridded["q0"].values, (1 + 1j) * np.array([[0, 3], [1, 4], [2, 5]])
        )


def test_to_gridded_dataset_v2_3d():
    x0, x1, x2 = (
        grid.ravel() for grid in np.meshgrid([0.0, 1.0], [10.0, 20.0, 30.0], [5.0, 6.0])
    )
    dataset = _v2_grid_dataset([x0, x1, x2])

    gridded = dh.to_gridded_dataset(dataset)

    assert gridded["q0"].dims == ("x0", "x1", "x2")
    assert dict(gridded.sizes) == {"x0": 2, "x1": 3, "x2": 2}
    for k in range(len(x0)):
        value = gridded["q0"].sel(x0=x0[k], x1=x1[k], x2=x2[k]).item()
        assert value == k * (1 + 1j)


def test_to_gridded_dataset_v2_fills_missing_points_with_nan():
    x0, x1 = _grid_2x3()
    dataset = _v2_grid_dataset([x0[:5], x1[:5]])  # the last point is missing

    gridded = dh.to_gridded_dataset(dataset)

    assert np.isnan(gridded["q0"].sel(x0=2.0, x1=20.0).item())
    assert gridded["q0"].sel(x0=1.0, x1=20.0).item() == 4 * (1 + 1j)


def test_to_gridded_dataset_v2_rejects_setpoints_that_are_not_unique():
    dataset = _v2_grid_dataset([np.array([0.0, 1.0, 0.0]), np.array([5.0, 5.0, 5.0])])

    with pytest.raises(ValueError, match="are not unique"):
        dh.to_gridded_dataset(dataset)


def test_to_gridded_dataset_v2_with_one_of_two_settables_as_grid():
    # x1 depends on x0, as in coords_names=["x0"] for a legacy dataset.
    x0 = np.array([0.0, 1.0, 2.0])
    dataset = _v2_grid_dataset([x0, 2 * x0])

    gridded = dh.to_gridded_dataset(dataset, coords_names=["x0"])

    assert gridded["q0"].dims == ("x0",)
    assert gridded["x1"].dims == ("x0",)
    np.testing.assert_array_equal(gridded["x1"].values, 2 * x0)


def test_to_gridded_dataset_v2_follows_the_order_of_coords_names():
    dataset = _v2_grid_dataset(_grid_2x3())

    gridded = dh.to_gridded_dataset(dataset, coords_names=["x1", "x0"])

    assert gridded["q0"].dims == ("x1", "x0")
    assert gridded["q0"].sel(x0=1.0, x1=20.0).item() == 4 * (1 + 1j)


def test_to_gridded_dataset_v2_resets_grid_2d():
    dataset = _v2_grid_dataset(_grid_2x3(), attrs={"name": "grid", "grid_2d": True})

    gridded = dh.to_gridded_dataset(dataset)

    assert gridded.attrs["grid_2d"] is False
    assert dataset.attrs["grid_2d"] is True


def test_to_gridded_dataset_v2_rejects_a_coordinate_that_is_not_a_settable():
    dataset = _v2_grid_dataset([np.array([0.0, 1.0, 2.0])], extra_dim=True)

    with pytest.raises(ValueError, match="'quad' is not a settable"):
        dh.to_gridded_dataset(dataset, coords_names=["quad"])


@pytest.mark.parametrize("dimension", ["mc_point", "dim_0"])
def test_to_gridded_dataset_v2_ignores_the_dimension(dimension):
    # Code written for legacy datasets can pass dimension="dim_0" explicitly.
    dataset = _v2_grid_dataset([np.array([0.0, 1.0, 2.0])])

    gridded = dh.to_gridded_dataset(dataset, dimension=dimension)

    assert gridded["q0"].dims == ("x0",)


class TestToGriddedFast2D:
    """Tests for the internal ``_to_gridded_fast_2d`` fast path."""

    def test_returns_none_for_single_coord(self):
        """When only one coordinate is given the function should bail out."""
        ds = _make_flat_2d_dataset(5, 3)
        result = _to_gridded_fast_2d(ds, "dim_0", ["x0"])
        assert result is None

    def test_returns_none_for_three_coords(self):
        """When more than two coordinates are given the function should bail out."""
        n = 6
        x0 = np.tile(np.linspace(0, 1, 2), 3)
        x1 = np.repeat(np.linspace(0, 1, 3), 2)
        x2 = x0 + x1
        ds = xr.Dataset(
            {
                "x0": xr.DataArray(x0, dims=["dim_0"]),
                "x1": xr.DataArray(x1, dims=["dim_0"]),
                "x2": xr.DataArray(x2, dims=["dim_0"]),
                "y0": xr.DataArray(np.zeros(n), dims=["dim_0"]),
            }
        )
        result = _to_gridded_fast_2d(ds, "dim_0", ["x0", "x1", "x2"])
        assert result is None

    def test_returns_none_for_non_rectangular_dataset(self):
        """Non-rectangular data (without grid_2d) should return None."""
        # 5 * 3 = 15 points but we only give 14 → not rectangular
        n_inner, n_outer = 5, 3
        n = n_inner * n_outer - 1
        ds = xr.Dataset(
            {
                "x0": xr.DataArray(np.linspace(0, 1, n), dims=["dim_0"]),
                "x1": xr.DataArray(np.linspace(0, 1, n), dims=["dim_0"]),
                "y0": xr.DataArray(np.zeros(n), dims=["dim_0"]),
            }
        )
        assert _to_gridded_fast_2d(ds, "dim_0", ["x0", "x1"]) is None

    def test_correct_shape_and_dims(self):
        """Result should have two dimensions with the correct sizes."""
        n_inner, n_outer = 10, 4
        ds = _make_flat_2d_dataset(n_inner, n_outer)
        result = _to_gridded_fast_2d(ds, "dim_0", ["x0", "x1"])
        assert result is not None

        assert set(result.dims) == {"x0", "x1"}
        assert result.sizes["x0"] == n_inner
        assert result.sizes["x1"] == n_outer
        assert result["y0"].dims == tuple(sorted(["x0", "x1"]))

    def test_values_match_slow_path(self, tmp_test_data_dir):
        """Fast path should produce the same gridded values as the slow path."""
        dh.set_datadir(tmp_test_data_dir)
        tuid = "20200504-191556-002-4209ee"
        dset_orig = dh.load_dataset(tuid)

        # Slow (reference) result
        slow = dh.to_gridded_dataset(dset_orig)

        # Direct call of fast helper (bypasses to_gridded_dataset routing)
        fast = _to_gridded_fast_2d(dset_orig, "dim_0", ["x0", "x1"])
        assert fast is not None

        np.testing.assert_array_equal(
            np.sort(slow["y0"].values, axis=None),
            np.sort(fast["y0"].values, axis=None),
        )

    def test_coordinate_attributes_preserved(self):
        """DataArray attributes on x0 and x1 must survive the reshape."""
        x0_attrs = {"units": "V", "long_name": "Gate voltage"}
        x1_attrs = {"units": "Hz", "long_name": "Frequency"}
        ds = _make_flat_2d_dataset(8, 5, x0_attrs=x0_attrs, x1_attrs=x1_attrs)
        result = dh.to_gridded_dataset(ds, "dim_0", coords_names=["x0", "x1"])
        assert result["x0"].attrs == x0_attrs
        assert result["x1"].attrs == x1_attrs

    def test_dataset_attrs_preserved(self):
        """Top-level dataset attributes (tuid, etc.) must be preserved."""
        ds = _make_flat_2d_dataset(6, 3)
        result = _to_gridded_fast_2d(ds, "dim_0", ["x0", "x1"])
        assert result is not None
        assert result.attrs["tuid"] == ds.attrs["tuid"]

    def test_grid_2d_attr_bypasses_rect_check(self):
        """With ``grid_2d=True`` the rectangularity check is skipped."""
        # Construct a dataset where n_inner * n_outer == total, but grid_2d is set.
        n_inner, n_outer = 5, 4
        ds = _make_flat_2d_dataset(n_inner, n_outer, grid_2d=True)

        # Without grid_2d this would fail the rect check if counts were off; here it
        # should succeed because grid_2d bypasses the check entirely.
        result = _to_gridded_fast_2d(ds, "dim_0", ["x0", "x1"])
        assert result is not None
        assert result.sizes["x0"] == n_inner
        assert result.sizes["x1"] == n_outer

    def test_to_gridded_dataset_uses_fast_path_for_2d(self):
        """``to_gridded_dataset`` must delegate to the fast path for 2-D grids."""
        n_inner, n_outer = 12, 5
        ds = _make_flat_2d_dataset(n_inner, n_outer)

        reference = _to_gridded_fast_2d(ds, "dim_0", ["x0", "x1"])
        result = dh.to_gridded_dataset(ds, "dim_0", coords_names=["x0", "x1"])

        assert result is not None
        assert reference is not None
        np.testing.assert_array_equal(result["y0"].values, reference["y0"].values)

    def test_grid_2d_attr_reset_after_to_gridded(self):
        """``to_gridded_dataset`` must clear ``grid_2d`` on the returned dataset."""
        n_inner, n_outer = 6, 4
        ds = _make_flat_2d_dataset(n_inner, n_outer, grid_2d=True)
        result = dh.to_gridded_dataset(ds, "dim_0", coords_names=["x0", "x1"])
        assert result.attrs.get("grid_2d") is False

    def test_can_use_fast_2d_true_for_convention_dataset(self):
        ds = _make_flat_2d_dataset(5, 3)
        result = _can_use_fast_2d(ds, "dim_0", ["x0", "x1"])
        assert result is not None

    def test_can_use_fast_2d_false_for_extra_dim_coordinate(self):
        ds = _make_flat_2d_dataset(5, 3)
        ds = ds.assign_coords(current=xr.DataArray(ds["x1"].values, dims=["dim_0"]))
        assert _can_use_fast_2d(ds, "dim_0", ["x0", "x1"]) is None


def mk_dataset_complex_array(complex_float=1.0 + 5.0j, complex_int=1 + 4j):
    dataset = xr.Dataset(
        data_vars={
            "y0": ("dim_0", np.array([complex_int] * 5)),
            "y1": ("dim_0", np.array([complex_float] * 5)),
        },
        coords={"x0": np.linspace(0, 5, 5)},
    )
    return dataset


def test_qcodes_numpyjsonencoder():
    quantities_of_interest = {
        "python_tuple": (1, 2, 3, 4),
        "python_list": [1, 2, 3, 4],
        "numpy_array": np.array([1, 2, 3, 4]),
        "numpy_array_complex": np.array([1, 2], dtype=complex),
        "uncertainties_ufloat": uncertainties.ufloat(1.0, 2.0),
        "complex": complex(1.0, 2.0),
        "nan_value": float("nan"),
        "inf_value": float("inf"),
        "-inf_value": float("-inf"),
    }

    encoded = json.dumps(quantities_of_interest, cls=NumpyJSONEncoder, indent=4)
    decoded = json.loads(encoded, cls=dh.DecodeToNumpy)

    assert isinstance(decoded["python_tuple"], list)
    assert isinstance(decoded["python_list"], list)
    assert isinstance(decoded["numpy_array"], list | np.ndarray)
    assert decoded["uncertainties_ufloat"] == {
        "__dtype__": "UFloat",
        "nominal_value": 1.0,
        "std_dev": 2.0,
    }
    assert decoded["complex"] == {"__dtype__": "complex", "re": 1.0, "im": 2.0}
    assert decoded["numpy_array_complex"] == [
        {"__dtype__": "complex", "re": 1.0, "im": 0.0},
        {"__dtype__": "complex", "re": 2.0, "im": 0.0},
    ]
    assert np.isnan(decoded["nan_value"])
    assert decoded["inf_value"] == float("inf")
    assert decoded["-inf_value"] == float("-inf")


def test_decode_list_to_numpy():
    quantities_of_interest = {
        "python_tuple": (1, 2, 3, 4),
        "python_list": [1, 2, 3, 4],
        "numpy_array": np.array([1, 2, 3, 4]),
        "numpy_array_complex": np.array([1, 2], dtype=complex),
        "uncertainties_ufloat": uncertainties.ufloat(1.0, 2.0),
        "complex": complex(1.0, 2.0),
        "nan_value": float("nan"),
        "inf_value": float("inf"),
        "-inf_value": float("-inf"),
    }

    encoded = json.dumps(quantities_of_interest, cls=NumpyJSONEncoder, indent=4)
    decoded = json.loads(encoded, cls=dh.DecodeToNumpy, list_to_ndarray=True)

    assert isinstance(decoded["python_tuple"], np.ndarray)
    assert isinstance(decoded["python_list"], np.ndarray)
    assert isinstance(decoded["numpy_array"], np.ndarray)
    assert decoded["uncertainties_ufloat"] == {
        "__dtype__": "UFloat",
        "nominal_value": 1.0,
        "std_dev": 2.0,
    }
    assert decoded["complex"] == {"__dtype__": "complex", "re": 1.0, "im": 2.0}
    assert (
        decoded["numpy_array_complex"]
        == np.array(
            [
                {"__dtype__": "complex", "re": 1.0, "im": 0.0},
                {"__dtype__": "complex", "re": 2.0, "im": 0.0},
            ]
        )
    ).all()
    assert np.isnan(decoded["nan_value"])
    assert decoded["inf_value"] == float("inf")
    assert decoded["-inf_value"] == float("-inf")


def test_load_analysis_output_files(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    # We need to run an analysis first, so the files to be loaded are generated
    BasicAnalysis(tuid=TUID_1D_1PLOT).run()

    assert isinstance(
        dh.load_quantities_of_interest(TUID_1D_1PLOT, BasicAnalysis.__name__), dict
    )
    assert isinstance(
        dh.load_processed_dataset(TUID_1D_1PLOT, BasicAnalysis.__name__), xr.Dataset
    )


def test_is_uniformly_spaced_array():
    x0 = [1, 1.1, 1.2, 1.3, 1.4]
    x0_ng = [1, 1.1, 1.2, 1.3, 1.401]

    x1 = [1e-9, 1.1e-9, 1.2e-9, 1.3e-9, 1.4e-9]
    x1_ng = [1e-9, 1.1e-9, 1.2e-9, 1.3e-9, 1.401e-9]

    x2 = [1e9, 1.1e9, 1.2e9, 1.3e9, 1.4e9]
    x2_ng = [1e9, 1.1e9, 1.2e9, 1.3e9, 1.401e9]

    cases = [
        (True, x0),
        (True, x1),
        (True, x2),
        (False, x0_ng),
        (False, x1_ng),
        (False, x2_ng),
    ]

    for expected, points in cases:
        assert dh._is_uniformly_spaced_array(points) == expected


def test_concat_dataset(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    correct_tuids = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2021-10-29", t_stop="2021-10-30"
    )
    tuid_string = "test"
    tuid_wrong_list = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2021-10-29", t_stop="2021-10-30"
    ) + [5]
    tuid_wrong_values = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2021-10-29", t_stop="2021-10-30"
    ) + ["test"]
    dim_non_existing = "main_dim"

    with pytest.raises(TypeError):
        dh.concat_dataset(tuid_string)

    with pytest.raises(TypeError):
        dh.concat_dataset(tuid_wrong_list)

    with pytest.raises(FileNotFoundError):
        dh.concat_dataset(tuid_wrong_values)

    with pytest.raises(KeyError):
        dh.concat_dataset(correct_tuids, dim=dim_non_existing)

    new_dataset = dh.concat_dataset(correct_tuids)
    assert isinstance(new_dataset, xr.Dataset)
    assert len(new_dataset.dim_0) == 720
    assert isinstance(new_dataset["ref_tuids"], xr.DataArray)
    assert len(new_dataset["ref_tuids"]) == 720
    assert new_dataset["ref_tuids"].is_dataset_ref
    assert new_dataset.name == "Pulsed spectroscopy q4"


def test_concat_dataset_different_names(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuids = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2022-09-30", t_stop="2022-10-01"
    )

    new_dataset = dh.concat_dataset(tuids, name="Pulsed spectroscopy concat")
    assert new_dataset.name == "Pulsed spectroscopy concat"

    new_dataset = dh.concat_dataset(tuids)
    assert new_dataset.name == "Pulsed spectroscopy 0"

    # Concatenate the processed datasets
    new_dataset = dh.concat_dataset(
        tuids, analysis_name="QubitSpectroscopyAnalysis", dim="x0"
    )
    assert isinstance(new_dataset, xr.Dataset)
    assert len(new_dataset.x0) == 720
    assert isinstance(new_dataset["ref_tuids"], xr.DataArray)
    assert len(new_dataset["ref_tuids"]) == 720
    assert new_dataset["ref_tuids"].is_dataset_ref


# pylint: disable=redefined-outer-name
@pytest.fixture(scope="function", autouse=False)
def mock_instr_nested(request):
    """
    Set up an instrument with a sub module with the following structure

    instr
    -> a
    -> mod_a
        -> b
    -> mod_b
        -> mod_c
            -> c
    """

    instr = Instrument("DummyInstrument")

    instr.add_parameter("a", parameter_class=ManualParameter, unit="Hz")

    mod_a = InstrumentChannel(instr, "mod_a")
    mod_a.add_parameter("b", parameter_class=ManualParameter)
    instr.add_submodule("mod_a", mod_a)

    mod_b = InstrumentChannel(instr, "mod_b")
    mod_c = InstrumentChannel(instr, "mod_c")
    mod_b.add_submodule("mod_c", mod_c)
    mod_c.add_parameter("c", parameter_class=ManualParameter)

    instr.add_submodule("mod_b", mod_b)

    def cleanup_instruments():
        instr.close()

    request.addfinalizer(cleanup_instruments)

    return instr


# pylint: disable=invalid-name
def test_extract_parameter_from_snapshot(tmp_test_data_dir, mock_instr_nested):
    """
    Test that we can extract parameters from a snapshot, including those
    which are contained within submodules
    """
    # Always set datadir before instruments
    dh.set_datadir(tmp_test_data_dir)

    # set some random values
    mock_instr_nested.a(23)
    mock_instr_nested.mod_a.b(42)
    mock_instr_nested.mod_b.mod_c.c(23.1)

    # create snapshot
    snap = dh.snapshot()

    a = dh.extract_parameter_from_snapshot(snap, "DummyInstrument.a")["value"]
    a_unit = dh.extract_parameter_from_snapshot(snap, "DummyInstrument.a")["unit"]
    b = dh.extract_parameter_from_snapshot(snap, "DummyInstrument.mod_a.b")["value"]
    c = dh.extract_parameter_from_snapshot(snap, "DummyInstrument.mod_b.mod_c.c")[
        "value"
    ]

    assert a == 23
    assert a_unit == "Hz"
    assert b == 42
    assert c == 23.1

    # Modifying the extracted parameter does not modify the snapshot
    orig_snap = deepcopy(snap)
    b_dict = dh.extract_parameter_from_snapshot(snap, "DummyInstrument.mod_a.b")
    b_dict["value"] = 0
    assert (
        dh.extract_parameter_from_snapshot(snap, "DummyInstrument.mod_a.b")["value"]
        == 42
    )
    assert snap == orig_snap

    with pytest.raises(KeyError, match=re.escape("DummyInstrument.mod_a.missing")):
        dh.extract_parameter_from_snapshot(snap, "DummyInstrument.mod_a.missing")


def test_get_varying_parameter(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    parameter = "fluxcurrent.FBL_4"
    correct_tuids = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2021-10-29", t_stop="2021-10-30"
    )
    values = np.array([-0.00100625, -0.000996875, -0.0009875])

    varying_parameter_values = dh.get_varying_parameter_values(correct_tuids, parameter)
    assert isinstance(varying_parameter_values, np.ndarray)
    assert len(varying_parameter_values) == len(correct_tuids)
    assert varying_parameter_values == pytest.approx(values)


def test_get_varying_parameter_error(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    parameter = "fluxcurrent.FBL_4"
    non_existing_parameter = "fluxcurrent.FBL_5"
    correct_tuids = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2021-10-29", t_stop="2021-10-30"
    )
    tuid_string = "test"
    tuid_wrong_list = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2021-10-29", t_stop="2021-10-30"
    ) + [5]
    tuid_wrong_values = dh.get_tuids_containing(
        "Pulsed spectroscopy", t_start="2021-10-29", t_stop="2021-10-30"
    ) + ["test"]

    with pytest.raises(ValueError):
        dh.get_varying_parameter_values(tuid_string, parameter)

    with pytest.raises(TypeError):
        dh.get_varying_parameter_values(tuid_wrong_list, parameter)

    with pytest.raises(ValueError):
        dh.get_varying_parameter_values(tuid_wrong_values, parameter)

    with pytest.raises(KeyError):
        dh.get_varying_parameter_values(correct_tuids, non_existing_parameter)


@pytest.mark.parametrize("new_name", [None, "concat"])
def test_multi_experiment_data_extractor(tmp_test_data_dir, new_name):
    dh.set_datadir(tmp_test_data_dir)
    t_start = "20211029"
    t_stop = "20211030"
    parameter = "fluxcurrent.FBL_4"
    experiment = "Pulsed spectroscopy"
    experiment_wrong_type = 5
    expected_varying_parameter_values = np.array(
        [-0.00100625, -0.000996875, -0.0009875]
    )

    with pytest.raises(TypeError):
        dh.multi_experiment_data_extractor(
            experiment_wrong_type,
            parameter,
            new_name=new_name,
            t_start=t_start,
            t_stop=t_stop,
        )

    # Test filling in all parameters and new_name=None
    new_dataset = dh.multi_experiment_data_extractor(
        experiment,
        parameter,
        new_name=new_name,
        t_start=t_start,
        t_stop=t_stop,
    )
    assert len(new_dataset.dim_0) == 720
    assert TUID.is_valid(new_dataset.attrs["tuid"])
    assert isinstance(new_dataset.attrs["tuid"], str)
    assert new_dataset.x1.values == pytest.approx(
        np.repeat(expected_varying_parameter_values, 240)
    )
    if new_name is None:
        assert new_dataset.name == f"{experiment} vs {parameter}"
    else:
        assert new_dataset.name == new_name

    # Try concatenating the processed datasets
    new_dataset = dh.multi_experiment_data_extractor(
        experiment,
        parameter,
        new_name=new_name,
        t_start=t_start,
        t_stop=t_stop,
        analysis_name="QubitSpectroscopyAnalysis",
        dimension="x0",
    )
    assert len(new_dataset.dim_0) == 720
    assert TUID.is_valid(new_dataset.attrs["tuid"])
    assert isinstance(new_dataset.attrs["tuid"], str)
    assert new_dataset.x1.values == pytest.approx(
        np.repeat(expected_varying_parameter_values, 240)
    )
    if new_name is None:
        assert new_dataset.name == f"{experiment} vs {parameter}"
    else:
        assert new_dataset.name == new_name


def test_instrument_submodule_settable(mock_instr_nested):
    # Add parameter to test for edge case where parameters with same name but different
    # submodules are found correctly
    mock_instr_nested.add_parameter("c", parameter_class=ManualParameter)

    a = mock_instr_nested.a
    lst = dh._instrument_submodules_settable(a)
    assert len(lst) == 2
    assert mock_instr_nested in lst
    assert a in lst

    b = mock_instr_nested.mod_a.b
    lst = dh._instrument_submodules_settable(b)
    assert len(lst) == 3
    assert mock_instr_nested in lst
    assert mock_instr_nested.mod_a in lst
    assert b in lst

    c = mock_instr_nested.mod_b.mod_c.c
    lst = dh._instrument_submodules_settable(c)
    assert len(lst) == 4
    assert mock_instr_nested in lst
    assert mock_instr_nested.mod_b in lst
    assert mock_instr_nested.mod_b.mod_c in lst
    assert c in lst
    assert mock_instr_nested.c not in lst

    p = ManualParameter("test_parameter", label="Test parameter", unit="Hz")
    lst = dh._instrument_submodules_settable(p)
    assert len(lst) == 1
    assert p in lst

    c = mock_instr_nested.c
    lst = dh._instrument_submodules_settable(c)
    assert len(lst) == 2
    assert mock_instr_nested in lst
    assert c in lst
    assert mock_instr_nested.mod_b not in lst
    assert mock_instr_nested.mod_b.mod_c not in lst
    assert mock_instr_nested.mod_b.mod_c.c not in lst


def test_generate_long_name(mock_instr_nested):
    a = mock_instr_nested.a
    name = dh._generate_long_name(a)
    assert name == "DummyInstrument a"

    b = mock_instr_nested.mod_a.b
    name = dh._generate_long_name(b)
    assert name == "DummyInstrument mod_a b"

    c = mock_instr_nested.mod_b.mod_c.c
    name = dh._generate_long_name(c)
    assert name == "DummyInstrument mod_b mod_c c"

    p = ManualParameter("test_parameter", label="Test parameter", unit="Hz")
    name = dh._generate_long_name(p)
    assert name == "Test parameter"


def test_generate_name(mock_instr_nested):
    a = mock_instr_nested.a
    name = dh._generate_name(a)
    assert name == "DummyInstrument.a"

    b = mock_instr_nested.mod_a.b
    name = dh._generate_name(b)
    assert name == "DummyInstrument.mod_a.b"

    c = mock_instr_nested.mod_b.mod_c.c
    name = dh._generate_name(c)
    assert name == "DummyInstrument.mod_b.mod_c.c"

    p = ManualParameter("test_parameter", label="Test parameter", unit="Hz")
    name = dh._generate_name(p)
    assert name == "test_parameter"


def test_find_experiment_with_existing_tuid(tmp_experiments_with_metadata):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[0]
    result_metadata = dh.find_experiments(tuid=tuid)

    assert result_metadata
    for metadata in result_metadata:
        assert metadata["categories"] == exp_metadata[tuid]["categories"]
        assert metadata["title"] == exp_metadata[tuid]["title"]
        assert metadata["description"] == exp_metadata[tuid]["description"]


def test_find_experiment_raises_when_no_tuid_exists(tmp_experiments_with_metadata):
    with pytest.raises(FileNotFoundError):
        dh.find_experiments(tuid="1235432")


def test_find_experiment_with_tuid_category_and_title(tmp_experiments_with_metadata):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[0]
    category = exp_metadata[tuid]["categories"][0]
    title = exp_metadata[tuid]["title"]
    result_metadata = dh.find_experiments(tuid=tuid, category=category, title=title)

    assert result_metadata
    for metadata in result_metadata:
        assert metadata["categories"] == exp_metadata[tuid]["categories"]
        assert metadata["title"] == exp_metadata[tuid]["title"]
        assert metadata["description"] == exp_metadata[tuid]["description"]


def test_find_experiment_with_tuid_category_with_title_not_matching(
    tmp_experiments_with_metadata,
):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[0]
    category = exp_metadata[tuid]["categories"][0]
    with pytest.raises(ValueError):
        dh.find_experiments(tuid=tuid, category=category, title="No match")


def test_find_experiment_with_tuid_title_with_category_not_matching(
    tmp_experiments_with_metadata,
):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[0]
    title = exp_metadata[tuid]["title"]
    with pytest.raises(ValueError):
        dh.find_experiments(tuid=tuid, category="No match", title=title)


def test_find_experiment_with_existing_category_gets_multiple_results(
    tmp_experiments_with_metadata,
):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[0]
    category = exp_metadata[tuid]["categories"][0]
    occures = len(
        [... for value in exp_metadata.values() if category in value["categories"]]
    )
    result_metadata = dh.find_experiments(category=category)

    assert result_metadata
    assert len(result_metadata) == occures


def test_find_experiment_with_no_existing_category_gets_empty_list(
    tmp_experiments_with_metadata,
):
    result_metadata = dh.find_experiments(category="No match category")
    assert not result_metadata


def test_find_experiment_with_existing_title_gets_one_result(
    tmp_experiments_with_metadata,
):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[0]
    title = exp_metadata[tuid]["title"]
    result_metadata = dh.find_experiments(title=title)

    assert result_metadata
    assert len(result_metadata) == 1


def test_find_experiment_with_no_existing_title_gets_empty_list(
    tmp_experiments_with_metadata,
):
    result_metadata = dh.find_experiments(title="No match title")
    assert not result_metadata


def test_find_experiment_with_combination_of_category_and_title(
    tmp_experiments_with_metadata,
):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[2]
    title = exp_metadata[tuid]["title"]
    category = exp_metadata[tuid]["categories"][0]
    result_metadata = dh.find_experiments(category=category, title=title)

    assert result_metadata
    assert len(result_metadata) == 1
    for metadata in result_metadata:
        assert metadata["title"] == exp_metadata[tuid]["title"]
        assert category in metadata["categories"]


def test_find_experiment_with_category_exist_but_no_title_match(
    tmp_experiments_with_metadata,
):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[2]
    title = "No match"
    category = exp_metadata[tuid]["categories"][0]
    result_metadata = dh.find_experiments(category=category, title=title)

    assert not result_metadata


def test_find_experiment_with_existing_title_but_no_category_match(
    tmp_experiments_with_metadata,
):
    exp_metadata = tmp_experiments_with_metadata
    tuid = list(exp_metadata.keys())[2]
    title = exp_metadata[tuid]["title"]
    category = "No match"
    result_metadata = dh.find_experiments(category=category, title=title)

    assert not result_metadata


# Text coordinates are labels: they are stored once, not per point.


def _labelled_acquisition(value, labels=("X", "Y")):
    # The instrument coordinator gives text as object arrays.
    return xr.Dataset(
        {"q0": _binned_channel([value, 2 * value], "acq_index_q0")},
        coords={"quadrature": ("acq_index_q0", np.array(labels, dtype=object))},
    )


def _write_labelled_point(dataset, value, point, labels=("X", "Y")):
    return dh.write_acquisition_v2(
        dataset,
        [_labelled_acquisition(value, labels)],
        first_point=point,
        n_points=1,
        batched=False,
    )


def test_add_channels_v2_stores_a_text_coordinate_once():
    dataset = dh.add_channels_v2(_v2_frame(n_points=3), _labelled_acquisition(1j))

    assert dataset["quadrature"].dims == ("acq_index_q0",)
    assert dataset["quadrature"].values.tolist() == ["X", "Y"]
    assert dataset["quadrature"].dtype.kind == "U"
    assert dataset["q0"].dims == ("mc_point", "acq_index_q0")


def test_add_channels_v2_stores_a_text_coordinate_of_one_acquisition_as_a_scalar():
    acquisition = _one_point_acquisition(1j).assign_coords(state="cal")

    dataset = dh.add_channels_v2(_v2_frame(), acquisition)

    assert dataset["state"].dims == ()
    assert dataset["state"].item() == "cal"


def test_write_acquisition_v2_stores_a_text_label_once_for_all_points():
    dataset = _v2_frame(n_points=3)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for point in range(3):
            dataset = _write_labelled_point(dataset, (point + 1) * 1j, point)

    assert dataset["quadrature"].values.tolist() == ["X", "Y"]
    np.testing.assert_array_equal(dataset["q0"].values, [[1j, 2j], [2j, 4j], [3j, 6j]])


@pytest.mark.parametrize("labels", [("Y", "X"), ("Calibration", "Y")])
def test_write_acquisition_v2_warns_when_a_later_label_differs(labels):
    dataset = _write_labelled_point(_v2_frame(n_points=2), 1j, 0)

    with pytest.warns(UserWarning, match=r"coordinates \['quadrature'\] .* differ"):
        _write_labelled_point(dataset, 2j, 1, labels)

    assert dataset["quadrature"].values.tolist() == ["X", "Y"]
    np.testing.assert_array_equal(dataset["q0"].values, [[1j, 2j], [2j, 4j]])


def test_write_acquisition_v2_refuses_numbers_for_a_stored_text_label():
    dataset = _write_labelled_point(_v2_frame(n_points=2), 1j, 0)

    with pytest.raises(ValueError, match="quadrature.*text"):
        _write_labelled_point(dataset, 2j, 1, labels=(0.0, 1.0))


def test_write_acquisition_v2_stores_the_text_label_of_a_tagged_batch_once():
    quadrature = np.array(["X", "Y"] * 4, dtype=object)

    dataset = dh.write_acquisition_v2(
        _tag_frame(),
        [_tagged_acquisition([0, 0, 1, 1, 2, 2, 3, 3], np.arange(1, 9), quadrature)],
        first_point=0,
        n_points=4,
        batched=True,
    )

    assert dataset["quadrature"].dims == ("acq_index_q0",)
    assert dataset["quadrature"].values.tolist() == ["X", "Y"]
    assert dataset["tau"].dims == ("mc_point", "acq_index_q0")
    np.testing.assert_array_equal(
        dataset["q0"].values, [[1, 2], [3, 4], [5, 6], [7, 8]]
    )


def test_write_acquisition_v2_warns_when_the_labels_of_a_batch_differ():
    quadrature = np.array(["X", "Y", "X", "Y", "Y", "X", "X", "Y"], dtype=object)

    with pytest.warns(UserWarning, match=r"coordinates \['quadrature'\] .* differ"):
        dataset = dh.write_acquisition_v2(
            _tag_frame(),
            [_tagged_acquisition([0, 0, 1, 1, 2, 2, 3, 3], np.arange(8), quadrature)],
            first_point=0,
            n_points=4,
            batched=True,
        )

    assert dataset["quadrature"].values.tolist() == ["X", "Y"]


def test_a_stored_text_label_survives_saving_and_loading(tmp_path):
    dataset = dh.add_channels_v2(_v2_frame(n_points=3), _labelled_acquisition(1j))
    path = tmp_path / "labels.nc"

    dh.write_dataset(path, dataset)
    loaded = dh.load_dataset_from_path(path)

    assert loaded["quadrature"].values.tolist() == ["X", "Y"]
    assert loaded["quadrature"].dims == ("acq_index_q0",)


def test_index_text_labels_v2_makes_sel_work_on_a_label():
    dataset = _v2_frame(n_points=2)
    for point in range(2):
        dataset = _write_labelled_point(dataset, (point + 1) * 1j, point)

    indexed = dh.index_text_labels_v2(dataset)

    np.testing.assert_array_equal(indexed.sel(quadrature="Y")["q0"].values, [2j, 4j])
    assert "quadrature" not in dataset.indexes


def test_index_text_labels_v2_leaves_numbers_and_labels_with_two_dimensions_alone():
    dataset = _write_labelled_point(_v2_frame(n_points=2), 1j, 0)
    dataset = dataset.assign_coords(
        grid_label=(("mc_point", "acq_index_q0"), np.full((2, 2), "a")),
        amp=("mc_point", np.array([1.0, 2.0])),
    )

    indexed = dh.index_text_labels_v2(dataset)

    assert set(indexed.indexes) == set(dataset.indexes) | {"quadrature"}
