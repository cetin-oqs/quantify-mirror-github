# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name
# pylint: disable=too-many-lines
# pylint: disable=invalid-name
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
import itertools
from pathlib import Path
import random
import signal
import time
from types import SimpleNamespace
from unittest.mock import Mock
import warnings

import adaptive
import numpy as np
import pytest
from qcodes import validators as vals
from qcodes.instrument import ChannelTuple, Instrument
from qcodes.instrument_drivers.mock_instruments import DummyChannel, DummyInstrument
from qcodes.parameters import ManualParameter, Parameter
from scipy import optimize
import xarray as xr
from xarray import Dataset

from quantify import __version__ as _quantify_version
import quantify.data.handling as dh
from quantify.data.types import TUID
from quantify.measurement import control as control_module
from quantify.measurement.control import (
    MeasurementControl,
    grid_setpoints,
    reshape_adaptive_measure_return,
)
from quantify.measurement.services.ui_tool import UITool
from quantify.utilities.experiment_helpers import load_settings_onto_instrument
from quantify.utilities.general import without

# from quantify.visualization.instrument_monitor import InstrumentMonitor
from tests.fixtures.data import *  # noqa: F403

try:
    from adaptive import SKOptLearner

    WITH_SKOPTLEARNER = True
except ImportError:
    WITH_SKOPTLEARNER = False


# seed the randomization with fixed seed
random.seed(202104)
np.random.seed(202104)


def cosine_function(t, amplitude, frequency, phase):
    """A simple cosine function"""
    return amplitude * np.cos(2 * np.pi * frequency * t + phase)


def sine_function(t, amplitude, frequency, phase):
    return amplitude * np.sin(2 * np.pi * frequency * t + phase)


@pytest.fixture(scope="function")
def parameters():
    t = ManualParameter("t", initial_value=1, unit="s", label="Time")
    amp = ManualParameter("amp", initial_value=1, unit="V", label="Amplitude")
    freq = ManualParameter("freq", initial_value=1, unit="Hz", label="Frequency")
    other_freq = ManualParameter(
        "other_freq", initial_value=1, unit="Hz", label="Other frequency"
    )

    def sine_model():
        return sine_function(t(), amplitude=amp(), frequency=freq(), phase=0)

    def cosine_model():
        return cosine_function(t(), amplitude=amp(), frequency=freq(), phase=0)

    def cosine_model_2():
        return cosine_function(t(), amplitude=amp(), frequency=other_freq(), phase=0)

    class DualWave:  # pylint: disable=too-few-public-methods
        def __init__(self):
            self.name = ["sin", "cos"]
            self.unit = ["V", "V"]
            self.label = ["Sine", "Cosine"]

        def get(self):
            return np.array([sine_model(), cosine_model()])

    sig = Parameter(name="sig", label="Signal level", unit="V", get_cmd=cosine_model)

    # A signal that uses 4 parameters
    sig2 = Parameter(
        name="sig2",
        label="Signal level",
        unit="V",
        get_cmd=lambda: cosine_model() + cosine_model_2(),
    )

    return SimpleNamespace(
        t=t,
        amp=amp,
        freq=freq,
        other_freq=other_freq,
        sig=sig,
        sig2=sig2,
        DualWave=DualWave,
    )


class DummyParHolder(Instrument):
    def __init__(self, name):
        super().__init__(name)

        for parname in ["x", "y", "z", "x0", "y0", "z0"]:
            self.add_parameter(
                parname,
                unit="m",
                parameter_class=ManualParameter,
                vals=vals.Numbers(),
                initial_value=0.0,
            )

        self.add_parameter(
            "noise",
            unit="V",
            label="white noise amplitude",
            parameter_class=ManualParameter,
            vals=vals.Numbers(),
            initial_value=0,
        )

        self.add_parameter(
            "delay",
            unit="s",
            label="Sampling delay",
            parameter_class=ManualParameter,
            vals=vals.Numbers(),
            initial_value=0,
        )

        self.add_parameter("parabola", unit="V", get_cmd=self._measure_parabola)

    def _measure_parabola(self):
        time.sleep(self.delay())
        return (
            (self.x() - self.x0()) ** 2
            + (self.y() - self.y0()) ** 2
            + (self.z() - self.z0()) ** 2
            + self.noise() * np.random.rand(1)
        )


@pytest.fixture(scope="module")
def dummy_parabola():
    yield (instrument := DummyParHolder("parabola"))
    instrument.close()


@pytest.fixture(scope="module")
def dummy_batched_parabola():
    instrument = DummyParHolder("parabola_batched")
    instrument.parabola.batched = True
    instrument.x.vals = vals.MultiType(instrument.x.vals, vals.Arrays())
    instrument.y.vals = vals.MultiType(instrument.y.vals, vals.Arrays())
    yield instrument
    instrument.close()


def custom_adaptive_batched(
    cost_func,
    max_iterations: int = 3,
    bounds: tuple[tuple[float, float], ...] = ((-50, 50), (-50, 50)),
    npts: tuple[int, int] = (10, 20),
    initial_guess: tuple[float, ...] = (0, 0),
):
    """Simple batched adaptive function.

    This function runs a batched measurement, and repositions the grid around the
    measurement minimum after each iteration. The grid is scaled down in each
    subsequent iteration, to zoom in on the minimum.

    Args:
        cost_func: The cost function to minimize.
        max_iterations: The maximum number of iterations to run.
        bounds: The initial bounds for the setpoints.
        npts: The number of points to sample in each dimension.
        initial_guess: The initial guess for the minimum.
    """
    minimum = initial_guess
    for iteration in range(max_iterations):
        # Define the setpoints for this iteration.
        scale = 1 / (1 + iteration)
        x = minimum[0] + scale * np.linspace(*bounds[0], npts[0])
        y = minimum[1] + scale * np.linspace(*bounds[1], npts[1])

        # Grid the setpoints
        xgrid, ygrid = np.meshgrid(x, y)
        xgrid = xgrid.flatten()
        ygrid = ygrid.flatten()

        # Run the cost function on the grid in one go
        iteration_values = cost_func([xgrid, ygrid])

        # Determine the 'optimum' based on the cost function for the next iteration
        minimum_idx = np.argmin(iteration_values)
        minimum = (float(xgrid[minimum_idx]), float(ygrid[minimum_idx]))


def batched_mock_values(setpoints):
    assert isinstance(setpoints, np.ndarray)
    return np.sin(setpoints / np.pi)


class DummyBatchedSettable:
    def __init__(self):
        self.name = "DummyBatchedSettable"
        self.label = "Amp"
        self.unit = "V"
        self.batched = True
        # If present must be an integer to comply with JSON schema
        self.batch_size = 0xFFFF
        self.setpoints = []

    def set(self, setpoints):
        self.setpoints = setpoints

    def get(self):
        return self.setpoints


class DummyBatchedGettable:  # pylint: disable=too-many-instance-attributes
    # settables are passed for tests purposes only
    def __init__(self, settables, noise=0.0):
        self.name = ["DummyBatchedGettable_0"]
        self.unit = ["W"]
        self.label = ["Watts"]
        self.batched = True
        # If present must be an integer to comply with JSON schema
        self.batch_size = 0xFFFF
        self.settables = [settables] if not isinstance(settables, list) else settables
        self.noise = noise
        self.get_func = batched_mock_values

    def set_return_2d(self):
        self.name.append("DummyBatchedGettable_1")
        self.unit.append("V")
        self.label.append("Amp")

    def prepare(self):
        assert len(self.settables) > 0
        for settable in self.settables:
            assert settable is not None

    def _get_data(self):
        return np.array([spar.get() for spar in self.settables])

    def get(self):
        data = self._get_data()
        data = self.get_func(data)
        noise = self.noise * (np.random.rand(1, data.shape[1]) - 0.5)
        data += noise
        return data[0 : len(self.name), :]


@pytest.fixture(scope="module")
def meas_ctrl(tmp_path_factory):
    prev_datadir = dh._datadir  # type: ignore
    tmpdir = tmp_path_factory.mktemp("mc_datadir")
    dh.set_datadir(str(tmpdir))
    meas_ctrl = MeasurementControl(name="meas_ctrl")
    yield meas_ctrl
    meas_ctrl.close()
    dh._datadir = prev_datadir  # type: ignore


@pytest.fixture(scope="function")
def meas_ctrl_empty(tmp_path_factory):
    prev_datadir = dh._datadir  # type: ignore
    tmpdir = tmp_path_factory.mktemp("mc_datadir_empty")
    dh.set_datadir(str(tmpdir))
    meas_ctrl = MeasurementControl(name="meas_ctrl_empty")
    yield meas_ctrl
    meas_ctrl.close()
    dh._datadir = prev_datadir  # type: ignore


def test_name(meas_ctrl):
    assert meas_ctrl.name == "meas_ctrl"


def test_save_data(meas_ctrl, parameters):
    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(np.array([0, 1, 2, 3]))
    meas_ctrl.gettables(parameters.sig)

    dataset = meas_ctrl.run(save_data=False)
    with pytest.raises(FileNotFoundError):
        _ = dh.locate_experiment_container(dataset.tuid)

    dataset = meas_ctrl.run(save_data=True)
    _ = dh.locate_experiment_container(dataset.tuid)
    _ = dh.load_dataset(dataset.tuid)
    _ = dh.load_snapshot(dataset.tuid)


def test_repr(meas_ctrl, parameters):
    number_points = 5
    xvals = np.linspace(0, 2, number_points)
    yvals = np.linspace(0, 1, number_points * 2)

    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(xvals)
    meas_ctrl.gettables(parameters.sig)
    repr1 = repr(meas_ctrl)
    _ = meas_ctrl.run()
    repr2 = repr(meas_ctrl)
    expected = (
        "<MeasurementControl: meas_ctrl>\n"
        "    settables: ['t']\n"
        "    gettables: ['sig']\n"
        f"    setpoints shape: ({len(xvals)}, 1)\n"
    )
    assert repr1 == repr2 == expected

    meas_ctrl.setpoints_grid([xvals, yvals])
    repr1 = repr(meas_ctrl)
    expected = (
        "<MeasurementControl: meas_ctrl>\n"
        "    settables: ['t']\n"
        "    gettables: ['sig']\n"
        f"    setpoints_grid input shapes: [({len(xvals)},), ({len(yvals)},)]\n"
    )
    assert repr1 == expected

    meas_ctrl.settables([parameters.t, parameters.amp])
    _ = meas_ctrl.run()
    repr2 = repr(meas_ctrl)
    expected = (
        "<MeasurementControl: meas_ctrl>\n"
        "    settables: ['t', 'amp']\n"
        "    gettables: ['sig']\n"
        f"    setpoints_grid input shapes: [({len(xvals)},), ({len(yvals)},)]\n"
        f"    setpoints shape: ({len(xvals) * len(yvals)}, 2)\n"
    )
    assert repr2 == expected


def test_setpoints(meas_ctrl):
    x = np.linspace(0, 10, 11)
    meas_ctrl.setpoints(x)
    assert np.array_equal(meas_ctrl._setpoints[0], x)

    x = np.random.rand(15, 2)
    meas_ctrl.setpoints(x)
    assert np.array_equal(meas_ctrl._setpoints, x.T)

    x = np.random.rand(15, 4)
    meas_ctrl.setpoints(x)
    assert np.array_equal(meas_ctrl._setpoints, x.T)


def test_iterative_1d(meas_ctrl, parameters):
    xvals = np.linspace(0, 2 * np.pi, 31)

    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(xvals)
    meas_ctrl.gettables(parameters.sig)
    dset = meas_ctrl.run()

    assert TUID.is_valid(dset.attrs["tuid"])

    expected_vals = cosine_function(t=xvals, amplitude=1, frequency=1, phase=0)

    assert np.array_equal(dset["x0"].values, xvals)
    assert np.array_equal(dset["y0"].values, expected_vals)

    assert isinstance(dset, xr.Dataset)
    assert set(dset.variables.keys()) == {"x0", "y0"}
    assert np.array_equal(dset["x0"], xvals)
    assert dset["x0"].attrs == {
        "name": "t",
        "long_name": "Time",
        "units": "s",
        "batched": False,
    }
    assert dset["y0"].attrs == {
        "name": "sig",
        "long_name": "Signal level",
        "units": "V",
        "batched": False,
    }


def test_iterative_1d_multi_return(meas_ctrl, parameters):
    xvals = np.linspace(0, 2 * np.pi, 31)

    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(xvals)
    meas_ctrl.gettables(parameters.DualWave())
    dset = meas_ctrl.run()

    exp_y0 = sine_function(xvals, 1, 1, 0)
    exp_y1 = cosine_function(xvals, 1, 1, 0)

    assert set(dset.variables.keys()) == {"x0", "y0", "y1"}
    np.testing.assert_array_equal(dset["y0"], exp_y0)
    np.testing.assert_array_equal(dset["y1"], exp_y1)


def test_soft_averages_iterative_1d(meas_ctrl, parameters):
    def rand():
        return random.uniform(0.0, parameters.t())

    rand_get = Parameter(name="sig", label="Signal level", unit="V", get_cmd=rand)
    setpoints = np.arange(100.0)
    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(setpoints)
    meas_ctrl.gettables(rand_get)
    r_dset = meas_ctrl.run("random")

    avg_dset = meas_ctrl.run("averaged", soft_avg=50)

    expected_vals = 0.5 * np.arange(100.0)
    r_delta = abs(r_dset["y0"].values - expected_vals)
    avg_delta = abs(avg_dset["y0"].values - expected_vals)
    assert np.mean(avg_delta) < np.mean(r_delta)


def test_batched_1d(meas_ctrl):
    x = np.linspace(0, 10, 5)
    device = DummyBatchedSettable()
    meas_ctrl.settables(device)
    meas_ctrl.setpoints(x)
    # settables are passed for test purposes only, this is not a design pattern!
    meas_ctrl.gettables(DummyBatchedGettable(device))
    dset = meas_ctrl.run()

    expected_vals = batched_mock_values(x)
    assert np.array_equal(dset["x0"].values, x)
    assert np.array_equal(dset["y0"].values, expected_vals)

    assert isinstance(dset, xr.Dataset)
    assert set(dset.variables.keys()) == {"x0", "y0"}
    assert dset["x0"].attrs == {
        "name": "DummyBatchedSettable",
        "long_name": "Amp",
        "units": "V",
        "batched": True,
        "batch_size": 0xFFFF,
    }
    assert dset["y0"].attrs == {
        "name": "DummyBatchedGettable_0",
        "long_name": "Watts",
        "units": "W",
        "batched": True,
        "batch_size": 0xFFFF,
    }


def test_batched_batch_size_1d(meas_ctrl):
    x = np.linspace(0, 10, 50)
    device = DummyBatchedSettable()
    meas_ctrl.settables(device)
    meas_ctrl.setpoints(x)
    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(device)
    # Must be specified otherwise all setpoints will be passed to the settable
    gettable.batch_size = 10
    meas_ctrl.gettables(gettable)
    dset = meas_ctrl.run(save_data=False)

    expected_vals = batched_mock_values(x)
    assert np.array_equal(dset["x0"].values, x)
    assert np.array_equal(dset["y0"].values, expected_vals)


def test_measurement_description(meas_ctrl, parameters):
    number_points = 5
    xvals = np.linspace(0, 2, number_points)
    yvals = np.linspace(0, 1, number_points * 2)

    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(xvals)
    meas_ctrl.gettables(parameters.sig)
    _ = meas_ctrl.run()
    descr = meas_ctrl.measurement_description()
    expected = {
        "name": "",
        "settables": ["t"],
        "gettables": ["sig"],
        "setpoints_shape": (number_points, 1),
        "soft_avg": 1,
    }
    assert without(descr, ["acquired_dataset"]) == expected

    meas_ctrl.setpoints_grid([xvals, yvals])

    meas_ctrl.settables([parameters.t, parameters.amp])
    _ = meas_ctrl.run()
    descr = meas_ctrl.measurement_description()
    expected = {
        "name": "",
        "settables": ["t", "amp"],
        "gettables": ["sig"],
        "setpoints_shape": (len(xvals) * len(yvals), 2),
        "soft_avg": 1,
    }
    assert without(descr, ["acquired_dataset"]) == expected


def test_soft_averages_batched_1d(meas_ctrl):
    setpoints = np.arange(50.0)
    settable = DummyBatchedSettable()
    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(settable)
    gettable.noise = 0.4
    meas_ctrl.settables(settable)
    meas_ctrl.setpoints(setpoints)
    meas_ctrl.gettables(gettable)
    noisy_dset = meas_ctrl.run("noisy", save_data=False)
    xn_0 = noisy_dset["x0"].values
    expected_vals = batched_mock_values(xn_0)
    yn_0 = abs(noisy_dset["y0"].values - expected_vals)

    avg_dset = meas_ctrl.run("averaged", soft_avg=1000)
    yavg_0 = abs(avg_dset["y0"].values - expected_vals)

    np.testing.assert_array_equal(xn_0, setpoints)
    assert np.mean(yn_0) > np.mean(yavg_0)
    np.testing.assert_array_almost_equal(yavg_0, np.zeros(len(xn_0)), decimal=2)


def test_iterative_set_batched_get_1d_raises(meas_ctrl, parameters):
    # Mixing iterative and batched settables is allowed as long
    # as at least one settable is batched.

    setpoints = np.linspace(0, 360, 8)
    meas_ctrl.settables(parameters.t)  # iterative settable
    meas_ctrl.setpoints(setpoints)

    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(parameters.t)
    meas_ctrl.gettables(gettable)  # batched gettable
    with pytest.raises(
        RuntimeError,
        match=r"At least one settable must have `settable.batched=True`",
    ):
        meas_ctrl.run("raises")


def test_iterative_2d_grid(meas_ctrl, parameters):
    times = np.linspace(0, 5, 20)
    amps = np.linspace(-1, 1, 5)

    meas_ctrl.settables([parameters.t, parameters.amp])
    meas_ctrl.setpoints_grid([times, amps])

    exp_sp = grid_setpoints([times, amps])

    meas_ctrl.gettables(parameters.sig)
    dset = meas_ctrl.run()

    assert np.array_equal(meas_ctrl._setpoints, exp_sp)

    assert TUID.is_valid(dset.attrs["tuid"])

    expected_vals = cosine_function(
        t=exp_sp[0], amplitude=exp_sp[1], frequency=1, phase=0
    )

    assert np.array_equal(dset["x0"].values, exp_sp[0])
    assert np.array_equal(dset["x1"].values, exp_sp[1])
    assert np.array_equal(dset["y0"].values, expected_vals)

    # Test properties of the dataset
    assert isinstance(dset, xr.Dataset)
    assert set(dset.variables.keys()) == {"x0", "x1", "y0"}

    assert all(e in dset["x0"].values for e in times)
    assert all(e in dset["x1"].values for e in amps)

    assert dset["x0"].attrs == {
        "name": "t",
        "long_name": "Time",
        "units": "s",
        "batched": False,
    }
    assert dset["x1"].attrs == {
        "name": "amp",
        "long_name": "Amplitude",
        "units": "V",
        "batched": False,
    }
    assert dset["y0"].attrs == {
        "name": "sig",
        "long_name": "Signal level",
        "units": "V",
        "batched": False,
    }


@pytest.mark.parametrize(
    "lazy_set_parameter,lazy_set_argument,lazy_set_turned_on",
    [
        (True, True, True),
        (True, False, False),
        (False, True, True),
        (False, False, False),
        (True, None, True),
        (False, None, False),
    ],
)
def test_iterative_2d_grid_with_lazy_set(
    meas_ctrl, lazy_set_parameter, lazy_set_argument, lazy_set_turned_on, parameters
):
    parameters.t.set = Mock(wraps=parameters.t.set)
    parameters.amp.set = Mock(wraps=parameters.amp.set)

    times = np.linspace(0, 5, 20)
    amps = np.linspace(-1, 1, 5)

    meas_ctrl.settables([parameters.t, parameters.amp])
    meas_ctrl.setpoints_grid([times, amps])

    exp_sp = grid_setpoints([times, amps])

    meas_ctrl.gettables(parameters.sig)
    # the lazy_set_argument should override the lazy_set_parameter
    meas_ctrl.lazy_set(lazy_set_parameter)
    dset = meas_ctrl.run(lazy_set=lazy_set_argument)

    # if lazy_set is turned on, verify that the slow axis (amp) was only called each
    # row (=5 times), but the fast
    # axis (times) each time (=100 times). Otherwise, both should be set each time.
    assert parameters.t.set.call_count == 100
    if lazy_set_turned_on:
        assert parameters.amp.set.call_count == 5
    else:
        assert parameters.amp.set.call_count == 20 * 5

    assert np.array_equal(meas_ctrl._setpoints, exp_sp)

    assert TUID.is_valid(dset.attrs["tuid"])

    expected_vals = cosine_function(
        t=exp_sp[0], amplitude=exp_sp[1], frequency=1, phase=0
    )

    assert np.array_equal(dset["x0"].values, exp_sp[0])
    assert np.array_equal(dset["x1"].values, exp_sp[1])
    assert np.array_equal(dset["y0"].values, expected_vals)

    # Test properties of the dataset
    assert set(dset.variables.keys()) == {"x0", "x1", "y0"}

    assert all(e in dset["x0"].values for e in times)
    assert all(e in dset["x1"].values for e in amps)

    assert dset["x0"].attrs == {
        "name": "t",
        "long_name": "Time",
        "units": "s",
        "batched": False,
    }
    assert dset["x1"].attrs == {
        "name": "amp",
        "long_name": "Amplitude",
        "units": "V",
        "batched": False,
    }
    assert dset["y0"].attrs == {
        "name": "sig",
        "long_name": "Signal level",
        "units": "V",
        "batched": False,
    }


def test_iterative_2d_arbitrary(meas_ctrl, parameters):
    r = np.linspace(0, 1.5, 50)
    dt = np.linspace(0, 1, 50)

    f = 10

    # create a fancy polar coordinates loop
    theta = np.cos(2 * np.pi * f * dt)

    def polar_coords(r, theta):
        x = r * np.cos(2 * np.pi * theta)
        y = r * np.sin(2 * np.pi * theta)
        return x, y

    x, y = polar_coords(r, theta)
    setpoints = np.column_stack([x, y])

    meas_ctrl.settables([parameters.t, parameters.amp])
    meas_ctrl.setpoints(setpoints)
    meas_ctrl.gettables(parameters.sig)
    dset = meas_ctrl.run()

    assert TUID.is_valid(dset.attrs["tuid"])

    expected_vals = cosine_function(t=x, amplitude=y, frequency=1, phase=0)

    assert np.array_equal(dset["x0"].values, x)
    assert np.array_equal(dset["x1"].values, y)
    assert np.array_equal(dset["y0"].values, expected_vals)


@pytest.mark.parametrize(
    "setpoints_x,setpoints_y,is_uniformly_spaced",
    [
        (np.linspace(0, 10, 101), np.linspace(10, 20, 101), True),
        (np.linspace(0, 10, 101) ** 2, np.linspace(10, 20, 101), False),
        (np.linspace(0, 10, 101) ** 2, np.linspace(10, 20, 101) ** 2, False),
    ],
)
def test_iterative_1d_with_two_settables_signals_plotmon_of_spacing(
    meas_ctrl, setpoints_x, setpoints_y, is_uniformly_spaced, parameters
):
    setpoints = np.column_stack((setpoints_x, setpoints_y))

    meas_ctrl.settables([parameters.freq, parameters.other_freq])
    meas_ctrl.setpoints(setpoints)
    meas_ctrl.gettables(parameters.sig)
    dset = meas_ctrl.run()

    assert dset.attrs["1d_2_settables_uniformly_spaced"] == is_uniformly_spaced


def test_plot_info_of_a_grid_is_kept_for_a_second_run(meas_ctrl_empty, parameters):
    meas_ctrl_empty.settables([parameters.t, parameters.amp])
    meas_ctrl_empty.gettables(parameters.sig)
    meas_ctrl_empty.setpoints_grid([np.linspace(0, 1, 3), np.linspace(0, 1, 2)])

    first = meas_ctrl_empty.run("grid_first")
    second = meas_ctrl_empty.run("grid_second")

    for dset in (first, second):
        assert dset.attrs["grid_2d"]
        assert dset.attrs["grid_2d_uniformly_spaced"]
        assert (dset.attrs["xlen"], dset.attrs["ylen"]) == (3, 2)


def test_plot_info_of_two_settables_is_kept_for_a_second_run(
    meas_ctrl_empty, parameters
):
    setpoints = np.column_stack((np.linspace(0, 1, 6), np.linspace(10, 20, 6)))
    meas_ctrl_empty.settables([parameters.freq, parameters.other_freq])
    meas_ctrl_empty.gettables(parameters.sig)
    meas_ctrl_empty.setpoints(setpoints)

    first = meas_ctrl_empty.run("two_settables_first")
    second = meas_ctrl_empty.run("two_settables_second")

    assert first.attrs["1d_2_settables_uniformly_spaced"]
    assert second.attrs["1d_2_settables_uniformly_spaced"]


def test_plot_info_of_a_grid_is_dropped_by_new_setpoints(meas_ctrl_empty, parameters):
    meas_ctrl_empty.settables([parameters.freq, parameters.other_freq])
    meas_ctrl_empty.gettables(parameters.sig)
    meas_ctrl_empty.setpoints_grid([np.linspace(0, 1, 3), np.linspace(0, 1, 2)])
    meas_ctrl_empty.setpoints(np.column_stack((np.linspace(0, 1, 6), np.arange(6.0))))

    dset = meas_ctrl_empty.run("no_longer_a_grid")

    assert not dset.attrs["grid_2d"]
    assert "xlen" not in dset.attrs
    assert "ylen" not in dset.attrs
    assert dset.attrs["1d_2_settables_uniformly_spaced"]


def test_plot_info_of_a_2d_grid_is_dropped_by_a_3d_grid(meas_ctrl_empty, parameters):
    meas_ctrl_empty.settables([parameters.t, parameters.amp])
    meas_ctrl_empty.setpoints_grid([np.linspace(0, 1, 3), np.linspace(0, 1, 2)])
    meas_ctrl_empty.settables([parameters.t, parameters.amp, parameters.freq])
    meas_ctrl_empty.setpoints_grid([np.linspace(0, 1, 2)] * 3)
    meas_ctrl_empty.gettables(parameters.sig)

    dset = meas_ctrl_empty.run("no_longer_a_2d_grid")

    assert not dset.attrs["grid_2d"]
    assert "xlen" not in dset.attrs
    assert "ylen" not in dset.attrs


def test_plot_info_is_kept_if_setting_the_setpoints_fails(meas_ctrl_empty, parameters):
    meas_ctrl_empty.settables([parameters.t, parameters.amp])
    meas_ctrl_empty.gettables(parameters.sig)
    meas_ctrl_empty.setpoints_grid([np.linspace(0, 1, 3), np.linspace(0, 1, 2)])

    with pytest.raises(AttributeError):  # A list has no reshape.
        meas_ctrl_empty.setpoints([1, 2, 3])
    dset = meas_ctrl_empty.run("setpoints_failed")

    assert dset.attrs["grid_2d"]
    assert (dset.attrs["xlen"], dset.attrs["ylen"]) == (3, 2)


def test_batched_2d_grid(meas_ctrl):
    times = np.linspace(10, 20, 3)
    amps = np.linspace(0, 10, 5)

    settables = [DummyBatchedSettable(), DummyBatchedSettable()]
    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(settables)
    meas_ctrl.settables(settables)
    meas_ctrl.setpoints_grid([times, amps])
    meas_ctrl.gettables(gettable)
    dset = meas_ctrl.run("2D batched", save_data=False)

    exp_sp = grid_setpoints([times, amps])
    assert np.array_equal(exp_sp, meas_ctrl._setpoints)
    assert np.array_equal(dset["x0"].values, exp_sp[0])
    assert np.array_equal(dset["x1"].values, exp_sp[1])

    expected_vals = batched_mock_values(dset["x0"].values)
    assert np.array_equal(dset["y0"].values, expected_vals)

    # Test properties of the dataset
    assert isinstance(dset, xr.Dataset)

    assert dset["x0"].attrs == {
        "name": "DummyBatchedSettable",
        "long_name": "Amp",
        "units": "V",
        "batched": True,
        "batch_size": 0xFFFF,
    }
    assert dset["x1"].attrs == {
        "name": "DummyBatchedSettable",
        "long_name": "Amp",
        "units": "V",
        "batched": True,
        "batch_size": 0xFFFF,
    }
    assert dset["y0"].attrs == {
        "name": "DummyBatchedGettable_0",
        "long_name": "Watts",
        "units": "W",
        "batched": True,
        "batch_size": 0xFFFF,
    }


def test_iterative_outer_loop_with_inner_batched_2d(meas_ctrl, parameters):
    meas_ctrl.settables([parameters.t, parameters.freq])
    times = np.linspace(0, 15, 20)
    freqs = np.linspace(0.1, 1, 10)
    setpoints = [times, freqs]
    meas_ctrl.setpoints_grid(setpoints)

    # Using the same gettable for test purposes
    meas_ctrl.gettables([parameters.sig, parameters.sig])

    parameters.t.batched = True
    parameters.freq.batched = False

    # Must be specified otherwise all setpoints will be passed to the settable
    parameters.sig.batch_size = len(times)
    parameters.sig.batched = True

    dset = meas_ctrl.run("iterative-outer-loop-with-inner-batched-2D")

    np_array_setpoints = meas_ctrl._setpoints
    expected_vals = cosine_function(
        t=np_array_setpoints[0],
        frequency=np_array_setpoints[1],
        amplitude=1,
        phase=0,
    )
    assert np.array_equal(dset["y0"].values, expected_vals)


def test_batched_2d_grid_multi_return(meas_ctrl):
    times = np.linspace(10, 20, 3)
    amps = np.linspace(0, 10, 5)

    settables = [DummyBatchedSettable(), DummyBatchedSettable()]
    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(settables)
    gettable.set_return_2d()
    meas_ctrl.settables(settables)
    meas_ctrl.setpoints_grid([times, amps])
    meas_ctrl.gettables(gettable)
    dset = meas_ctrl.run("2D batched multi return")

    exp_sp = grid_setpoints([times, amps])
    assert np.array_equal(exp_sp, meas_ctrl._setpoints)
    assert np.array_equal(dset["x0"].values, exp_sp[0])
    assert np.array_equal(dset["x1"].values, exp_sp[1])

    expected_vals = batched_mock_values(
        np.stack((dset["x0"].values, dset["x1"].values))
    )
    assert np.array_equal(dset["y0"].values, expected_vals[0])
    assert np.array_equal(dset["y1"].values, expected_vals[1])


def test_batched_2d_grid_multi_return_soft_avg(meas_ctrl):
    x0 = np.arange(5)
    x1 = np.linspace(5, 10, 5)
    settables = [DummyBatchedSettable(), DummyBatchedSettable()]
    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(settables)
    gettable.noise = 0.2
    gettable.set_return_2d()
    meas_ctrl.settables(settables)
    meas_ctrl.setpoints_grid([x0, x1])
    meas_ctrl.gettables(gettable)
    noisy_dset = meas_ctrl.run("noisy_batched_grid")

    expected_vals = batched_mock_values(
        np.stack((noisy_dset["x0"].values, noisy_dset["x1"]))
    )
    yn_0 = abs(noisy_dset["y0"].values - expected_vals[0])
    yn_1 = abs(noisy_dset["y1"].values - expected_vals[1])

    avg_dset = meas_ctrl.run("avg_batched_grid", soft_avg=1000)
    yavg_0 = abs(avg_dset["y0"].values - expected_vals[0])
    yavg_1 = abs(avg_dset["y1"].values - expected_vals[1])

    assert np.mean(yavg_0) < np.mean(yn_0)
    assert np.mean(yavg_1) < np.mean(yn_1)
    np.testing.assert_array_almost_equal(
        yavg_0, np.zeros(len(noisy_dset["x0"].values)), decimal=2
    )
    np.testing.assert_array_almost_equal(
        yavg_1, np.zeros(len(noisy_dset["x0"].values)), decimal=2
    )


def test_batched_2d_arbitrary(meas_ctrl):
    r = np.linspace(0, 1.5, 5)
    dt = np.linspace(0, 1, 5)
    f = 10
    theta = np.cos(2 * np.pi * f * dt)

    def polar_coords(r, theta):
        x = r * np.cos(2 * np.pi * theta)
        y = r * np.sin(2 * np.pi * theta)
        return x, y

    x, y = polar_coords(r, theta)
    setpoints = np.column_stack([x, y])

    settables = [DummyBatchedSettable(), DummyBatchedSettable()]
    meas_ctrl.settables(settables)
    meas_ctrl.setpoints(setpoints)
    # settables are passed for test purposes only, this is not a design pattern!
    meas_ctrl.gettables(DummyBatchedGettable(settables))
    dset = meas_ctrl.run()

    assert TUID.is_valid(dset.attrs["tuid"])

    expected_vals = batched_mock_values(x)

    assert np.array_equal(dset["x0"].values, x)
    assert np.array_equal(dset["x1"].values, y)
    assert np.array_equal(dset["y0"].values, expected_vals)


def test_variable_return_batched(meas_ctrl):
    counter_param = ManualParameter("counter", initial_value=0)

    def v_size(setpoints):
        idx = counter_param() % 3
        counter_param(counter_param() + 1)
        if idx == 0:
            return 2 * setpoints[:7]
        if idx == 1:
            return 2 * setpoints[:4]
        return 2 * setpoints[:]

    setpoints = np.arange(30.0)
    settable = DummyBatchedSettable()
    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(settable)
    gettable.get_func = v_size
    meas_ctrl.settables(settable)
    meas_ctrl.setpoints(setpoints)
    meas_ctrl.gettables(gettable)
    dset = meas_ctrl.run("varying")

    assert np.array_equal(dset["x0"], setpoints)
    assert np.array_equal(dset["y0"], 2 * setpoints)


def test_variable_return_batched_soft_avg(meas_ctrl):
    counter_param = ManualParameter("counter", initial_value=0)

    def v_size(setpoints):
        idx = counter_param() % 3
        counter_param(counter_param() + 1)
        if idx == 0:
            return 2 * setpoints[:7]
        if idx == 1:
            return 2 * setpoints[:4]
        return 2 * setpoints[:]

    setpoints = np.arange(30.0)
    settable = DummyBatchedSettable()
    # settables are passed for test purposes only, this is not a design pattern!
    gettable = DummyBatchedGettable(settable)
    gettable.get_func = v_size
    gettable.noise = 0.25
    meas_ctrl.settables(settable)
    meas_ctrl.setpoints(setpoints)
    meas_ctrl.gettables(gettable)
    dset = meas_ctrl.run("varying", soft_avg=1000)

    assert np.array_equal(dset["x0"], setpoints)
    np.testing.assert_array_almost_equal(dset.y0, 2 * setpoints, decimal=2)


def test_iterative_3d_grid(meas_ctrl, parameters):
    times = np.linspace(0, 5, 2)
    amps = np.linspace(-1, 1, 3)
    freqs = np.linspace(41000, 82000, 2)

    meas_ctrl.settables([parameters.t, parameters.amp, parameters.freq])
    meas_ctrl.setpoints_grid([times, amps, freqs])

    exp_sp = grid_setpoints([times, amps, freqs])

    meas_ctrl.gettables(parameters.sig)
    dset = meas_ctrl.run()

    assert np.array_equal(meas_ctrl._setpoints, exp_sp)

    assert TUID.is_valid(dset.attrs["tuid"])

    expected_vals = cosine_function(
        t=exp_sp[0], amplitude=exp_sp[1], frequency=exp_sp[2], phase=0
    )

    assert np.array_equal(dset["x0"].values, exp_sp[0])
    assert np.array_equal(dset["x1"].values, exp_sp[1])
    assert np.array_equal(dset["x2"].values, exp_sp[2])
    assert np.array_equal(dset["y0"].values, expected_vals)

    # Test properties of the dataset
    assert isinstance(dset, xr.Dataset)
    assert set(dset.variables.keys()) == {"x0", "x1", "x2", "y0"}
    assert all(e in dset["x0"] for e in times)
    assert all(e in dset["x1"] for e in amps)
    assert all(e in dset["x2"] for e in freqs)

    assert dset["x0"].attrs == {
        "name": "t",
        "long_name": "Time",
        "units": "s",
        "batched": False,
    }
    assert dset["x2"].attrs == {
        "name": "freq",
        "long_name": "Frequency",
        "units": "Hz",
        "batched": False,
    }
    assert dset["y0"].attrs == {
        "name": "sig",
        "long_name": "Signal level",
        "units": "V",
        "batched": False,
    }


def test_iterative_3d_multi_return(meas_ctrl, parameters):
    times = np.linspace(0, 5, 2)
    amps = np.linspace(-1, 1, 3)
    freqs = np.linspace(41000, 82000, 2)

    meas_ctrl.settables([parameters.t, parameters.amp, parameters.freq])
    meas_ctrl.setpoints_grid([times, amps, freqs])
    meas_ctrl.gettables([parameters.DualWave(), parameters.sig, parameters.DualWave()])
    dset = meas_ctrl.run()

    exp_sp = grid_setpoints([times, amps, freqs])
    exp_y0 = exp_y3 = sine_function(
        t=exp_sp[0], amplitude=exp_sp[1], frequency=exp_sp[2], phase=0
    )
    exp_y1 = exp_y2 = exp_y4 = cosine_function(
        t=exp_sp[0], amplitude=exp_sp[1], frequency=exp_sp[2], phase=0
    )

    np.testing.assert_array_equal(dset["y0"], exp_y0)
    np.testing.assert_array_equal(dset["y1"], exp_y1)
    np.testing.assert_array_equal(dset["y2"], exp_y2)
    np.testing.assert_array_equal(dset["y3"], exp_y3)
    np.testing.assert_array_equal(dset["y4"], exp_y4)


def test_batched_3d_multi_return_soft_averaging(meas_ctrl):
    def v_get(setpoints):
        return setpoints

    times = np.linspace(0, 5, 2)
    amps = np.linspace(-1, 1, 3)
    freqs = np.linspace(41000, 82000, 2)
    batched_settable_t = DummyBatchedSettable()
    batched_settable_0 = DummyBatchedSettable()
    batched_settable_1 = DummyBatchedSettable()
    # settables are passed for test purposes only, this is not a design pattern!
    nd_gettable = DummyBatchedGettable([batched_settable_0, batched_settable_1])
    nd_gettable.set_return_2d()
    # settables are passed for test purposes only, this is not a design pattern!
    noisy_gettable = DummyBatchedGettable([batched_settable_t])
    noisy_gettable.get_func = v_get
    noisy_gettable.noise = 0.25

    meas_ctrl.settables([batched_settable_t, batched_settable_0, batched_settable_1])
    meas_ctrl.setpoints_grid([times, amps, freqs])
    meas_ctrl.gettables([noisy_gettable, nd_gettable])
    dset = meas_ctrl.run(soft_avg=1000)

    exp_sp = grid_setpoints([times, amps, freqs])
    np.testing.assert_array_almost_equal(dset.y0, exp_sp[0], decimal=2)
    np.testing.assert_array_almost_equal(
        dset.y1, batched_mock_values(exp_sp[1]), decimal=4
    )
    np.testing.assert_array_almost_equal(
        dset.y2, batched_mock_values(exp_sp[2]), decimal=4
    )


def test_batched_attr_raises(meas_ctrl, parameters):
    times = np.linspace(0, 5, 3)
    freqs = np.linspace(41000, 82000, 8)

    parameters.freq.batched = True
    parameters.freq.batch_size = 8
    parameters.t.batched = False

    meas_ctrl.settables([parameters.freq, parameters.t])
    meas_ctrl.setpoints_grid([freqs, times])
    # Ensure forgetting this raises exception
    # sig.batched = True
    meas_ctrl.gettables(parameters.sig)

    with pytest.raises(RuntimeError):
        meas_ctrl.run()


def test_batched_grid_mixed(meas_ctrl, parameters):
    times = np.linspace(0, 5, 3)
    amps = np.linspace(-1, 1, 4)
    freqs = np.linspace(41000, 82000, 8)
    other_freqs = np.linspace(46000, 88000, 8)

    parameters.freq.batched = True
    parameters.freq.batch_size = 5  # odd size for extra test
    parameters.t.batched = False
    parameters.other_freq.batched = True
    parameters.other_freq.batch_size = 3  # odd size and different value for extra test
    parameters.amp.batched = False

    parameters.sig2.batched = True

    settables = [
        parameters.freq,
        parameters.t,
        parameters.other_freq,
        parameters.amp,
    ]
    meas_ctrl.settables(settables)
    setpoints = [freqs, times, other_freqs, amps]
    meas_ctrl.setpoints_grid(setpoints)
    meas_ctrl.gettables(parameters.sig2)
    dset = meas_ctrl.run("bla", soft_avg=2)

    assert isinstance(parameters.freq(), Iterable)
    assert not isinstance(parameters.t(), Iterable)
    assert isinstance(parameters.other_freq(), Iterable)
    assert not isinstance(parameters.amp(), Iterable)

    exp_sp = grid_setpoints(setpoints, settables=settables)
    assert np.array_equal(meas_ctrl._setpoints, exp_sp)

    _, _, _, _ = (
        parameters.freq(exp_sp[0]),
        parameters.t(exp_sp[1]),
        parameters.other_freq(exp_sp[2]),
        parameters.amp(exp_sp[3]),
    )
    assert np.array_equal(dset["y0"].values, parameters.sig2())


def test_adaptive_nelder_mead(meas_ctrl, dummy_parabola):
    meas_ctrl.settables([dummy_parabola.x, dummy_parabola.y])
    af_pars = {
        "adaptive_function": optimize.minimize,
        "x0": [-50, -50],
        "method": "Nelder-Mead",
    }
    dummy_parabola.noise(0.5)
    meas_ctrl.gettables(dummy_parabola.parabola)
    dset = meas_ctrl.run_adaptive("nelder_mead", af_pars)

    assert dset["x0"][-1] < 0.7
    assert dset["x1"][-1] < 0.7
    assert dset["y0"][-1] < 0.7
    # Adaptive sampling is never a uniform sweep; plotmon must not render it as one.
    assert not dset.attrs["1d_2_settables_uniformly_spaced"]


def test_adaptive_multi_return(meas_ctrl):
    freq = ManualParameter(name="frequency", unit="Hz", label="Frequency")
    amp = ManualParameter(name="amp", unit="V", label="Amplitude", initial_value=1)
    dummy = ManualParameter(name="dummy", unit="V", label="Dummy", initial_value=99)
    fwhm = 300
    resonance_freq = random.uniform(6e9, 7e9)

    def lorenz():
        return (
            amp()
            * ((fwhm / 2.0) ** 2)
            / ((freq() - resonance_freq) ** 2 + (fwhm / 2.0) ** 2)
        )

    # gimmick class for return
    class ResonancePlus:  # pylint: disable=too-few-public-methods
        def __init__(self):
            self.name = ["resonance", "dummy"]
            self.label = ["Amplitude", "Dummy"]
            self.unit = ["V", "V"]

        def get(self):
            return [lorenz(), dummy()]

    meas_ctrl.settables(freq)
    af_pars = {
        "adaptive_function": adaptive.learner.Learner1D,
        "goal": lambda l: l.npoints > 5,
        "bounds": (6e9, 7e9),
    }
    meas_ctrl.gettables([ResonancePlus(), dummy])
    dset = meas_ctrl.run_adaptive("multi return", af_pars)
    assert (dset["y1"].values == 99).all()
    assert (dset["y2"].values == 99).all()


def test_adaptive_bounds_1d(meas_ctrl):
    freq = ManualParameter(name="frequency", unit="Hz", label="Frequency")
    amp = ManualParameter(name="amp", unit="V", label="Amplitude", initial_value=1)
    fwhm = 300
    resonance_freq = random.uniform(6e9, 7e9)

    def lorenz():
        return (
            amp()
            * ((fwhm / 2.0) ** 2)
            / ((freq() - resonance_freq) ** 2 + (fwhm / 2.0) ** 2)
        )

    resonance = Parameter("resonance", unit="V", label="Amplitude", get_cmd=lorenz)

    meas_ctrl.settables(freq)
    af_pars = {
        "adaptive_function": adaptive.learner.Learner1D,
        "goal": lambda l: l.npoints > 20 * 20,
        "bounds": (6e9, 7e9),
    }
    meas_ctrl.gettables(resonance)
    _ = meas_ctrl.run_adaptive("adaptive sample", af_pars)


def test_adaptive_sampling(meas_ctrl, dummy_parabola):
    dummy_parabola.noise(0)
    meas_ctrl.settables([dummy_parabola.x, dummy_parabola.y])
    af_pars = {
        "adaptive_function": adaptive.learner.Learner2D,
        "goal": lambda l: l.npoints > 20 * 20,
        "bounds": ((-50, 50), (-20, 30)),
    }
    meas_ctrl.gettables(dummy_parabola.parabola)
    _ = meas_ctrl.run_adaptive("adaptive sample", af_pars)


@pytest.mark.parametrize(
    "lazy_set_parameter,lazy_set_argument,lazy_set_turned_on",
    [
        (True, True, True),
        (True, False, False),
        (False, True, True),
        (False, False, False),
        (True, None, True),
        (False, None, False),
    ],
)
def test_adaptive_sampling_with_lazy_set(
    meas_ctrl, dummy_parabola, lazy_set_parameter, lazy_set_argument, lazy_set_turned_on
):
    dummy_parabola.x.set = Mock(wraps=dummy_parabola.x.set)
    dummy_parabola.y.set = Mock(wraps=dummy_parabola.y.set)

    dummy_parabola.noise(0)
    meas_ctrl.settables([dummy_parabola.x, dummy_parabola.y])

    num_x = 5
    num_y = 20

    def _adaptive_function(meas_func, **_):
        """A simple adaptive function that executes a 2D sweep and conforms with
        the accepted interface for an adaptive function."""
        points = np.column_stack(
            [
                np.tile(np.linspace(-50, 50, num_x), num_y),
                np.repeat(np.linspace(-20, 30, num_y), num_x),
            ],
        )

        for setpoint in points:
            _ = meas_func(setpoint)

        # The meas_ctrl takes care of intercepting the measured values so no return
        # is specified here

    af_pars = {"adaptive_function": _adaptive_function}
    meas_ctrl.gettables(dummy_parabola.parabola)
    meas_ctrl.lazy_set(lazy_set_parameter)
    _ = meas_ctrl.run_adaptive("adaptive sample", af_pars, lazy_set=lazy_set_argument)

    # if lazy_set is turned on, verify that the adaptive algorithm did not set the
    # parameters each time
    if lazy_set_turned_on:
        assert dummy_parabola.x.set.call_count == num_x * num_y
        assert dummy_parabola.y.set.call_count == num_y
    else:
        assert dummy_parabola.x.set.call_count == num_x * num_y
        assert dummy_parabola.y.set.call_count == num_x * num_y


@pytest.mark.skipif(not WITH_SKOPTLEARNER, reason="scikit-optimize is not installed")
def test_adaptive_skoptlearner(meas_ctrl, dummy_parabola):
    dummy_parabola.noise(0)
    meas_ctrl.settables([dummy_parabola.x, dummy_parabola.y])
    af_pars = {
        "adaptive_function": SKOptLearner,
        "goal": lambda l: l.npoints > 15,
        "dimensions": [(-50.0, +50.0), (-20.0, +30.0)],
        "base_estimator": "gp",
        "acq_func": "EI",
        "acq_optimizer": "lbfgs",
    }
    meas_ctrl.gettables(dummy_parabola.parabola)
    _ = meas_ctrl.run_adaptive("skopt", af_pars)


def test_progress_callback(meas_ctrl, parameters):
    progress_param = ManualParameter("progress", initial_value=0)

    def set_progress_param_callable(progress):
        progress_param(progress)

    meas_ctrl.on_progress_callback(set_progress_param_callable)
    assert progress_param() == 0

    xvals = np.linspace(0, 2 * np.pi, 31)
    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(xvals)
    meas_ctrl.gettables(parameters.sig)
    meas_ctrl.run()

    assert progress_param() == 100


# @pytest.mark.skip(reason="Disable test for now")
# def test_meas_ctrl_insmon_integration():
#     inst_mon = InstrumentMonitor("insmon_meas_ctrl")
#     assert inst_mon.widget.getNodes()
#     inst_mon.close()


def test_instrument_settings_from_disk(dummy_parabola, tmp_test_data_dir):
    load_settings_onto_instrument(
        dummy_parabola, TUID("20200814-134652-492-fbf254"), tmp_test_data_dir
    )
    assert dummy_parabola.x() == 40.0
    assert dummy_parabola.y() == 90.0
    assert dummy_parabola.z() == -20.0
    assert dummy_parabola.delay() == 10.0

    non_existing = DummyParHolder("the_mac")
    with pytest.raises(ValueError, match='Instrument "the_mac" not found in snapshot'):
        load_settings_onto_instrument(
            non_existing, TUID("20200814-134652-492-fbf254"), tmp_test_data_dir
        )

    non_existing.close()


def test_exception_not_silenced_set_get(meas_ctrl, parameters):
    class BadSetter:
        def __init__(self):
            self.name = "spec_freq"
            self.label = "Frequency"
            self.unit = "Hz"
            self.soft = True
            # simulate user mistake
            # self.non_existing_param = param

        def prepare(self):
            # Exception expected
            print(self.non_existing_param)  # type: ignore # pylint: disable=no-member

        def set(self, _):
            pass

    meas_ctrl.settables(BadSetter())
    meas_ctrl.setpoints(np.linspace(0, 1, 10))
    meas_ctrl.gettables(parameters.freq)
    with pytest.raises(
        AttributeError,
        match="'BadSetter' object has no attribute 'non_existing_param'",
    ):
        meas_ctrl.run("This raises exception as expected")

    class BadGetter:
        def __init__(self):
            self.name = "mag"
            self.label = "Magnitude"
            self.unit = "a.u."
            self.soft = True
            # self.non_existing_param = param2

        def prepare(self):
            pass

        def get(self):
            print(self.non_existing_param)  # type: ignore # pylint: disable=no-member

        def finish(self):
            pass

    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(np.linspace(0, 1, 10) * 1e-9)
    meas_ctrl.gettables(BadGetter())
    with pytest.raises(
        AttributeError,
        match="'BadGetter' object has no attribute 'non_existing_param'",
    ):
        meas_ctrl.run("This raises exception as expected")


def test_keyboard_interrupt(meas_ctrl):
    class GettableUserInterrupt:  # pylint: disable=too-few-public-methods
        def __init__(self):
            self.name = "amp"
            self.label = "Amplitude"
            self.unit = "V"
            self._num_interrupts = 1

        def get(self):
            if time_par() == 3:
                for _ in range(self._num_interrupts):
                    # This same signal is sent when pressing `ctrl` + `c` or the
                    # "Stop kernel" button is pressed in a Jupyter(Lab) notebook
                    signal.raise_signal(signal.SIGINT)
            return time_par()

    time_par = ManualParameter(name="time", unit="s", label="Measurement Time")
    time_par.batched = False

    gettable = GettableUserInterrupt()

    meas_ctrl.settables(time_par)
    meas_ctrl.setpoints(np.arange(10))
    meas_ctrl.gettables(gettable)
    with pytest.raises(KeyboardInterrupt):
        meas_ctrl.run("interrupt_test")

    dset = meas_ctrl._dataset
    # we stop after 4th iteration
    assert sum(np.isnan(dset.y0) ^ 1) == 4

    # Ensure force stop still possible
    gettable._num_interrupts = 5
    meas_ctrl.settables(time_par)
    meas_ctrl.setpoints(np.arange(10))
    meas_ctrl.gettables(gettable)

    with pytest.raises(KeyboardInterrupt):
        meas_ctrl.run("interrupt_test_force")

    dset = meas_ctrl._dataset
    # we stop right away
    assert sum(np.isnan(dset.y0) ^ 1) == 3


def test_experiment_data(meas_ctrl):
    assert meas_ctrl.experiment_data.parameters == {}

    # Create some experiment_data
    experiment_data_1 = {
        "param_a": {
            "value": 0.25,
            "label": "parameter a",
            "unit": "Hz",
        },
        "param_b": {
            "value": -10,
        },
    }

    meas_ctrl.set_experiment_data(experiment_data_1)

    assert meas_ctrl.experiment_data.parameters.keys() == experiment_data_1.keys()
    assert meas_ctrl.experiment_data.param_a() == experiment_data_1["param_a"]["value"]
    assert (
        meas_ctrl.experiment_data.param_a.unit == experiment_data_1["param_a"]["unit"]
    )
    assert (
        meas_ctrl.experiment_data.param_a.label == experiment_data_1["param_a"]["label"]
    )
    assert meas_ctrl.experiment_data.param_b() == experiment_data_1["param_b"]["value"]

    # Set some new experiment_data, overwriting the previously saved values
    experiment_data_2 = {
        "param_b": {
            "value": 60,
        },
        "param_c": {
            "value": 12.4,
        },
    }

    meas_ctrl.set_experiment_data(experiment_data_2)

    assert meas_ctrl.experiment_data.parameters.keys() == experiment_data_2.keys()
    assert meas_ctrl.experiment_data.param_b() == experiment_data_2["param_b"]["value"]
    assert meas_ctrl.experiment_data.param_c() == experiment_data_2["param_c"]["value"]

    # Set some new experiment_data, keeping the old parameters and changing
    # them if necessary
    experiment_data_3 = {
        "param_b": {
            "value": 70,
        },
        "param_d": {
            "value": 1.1,
        },
    }

    meas_ctrl.set_experiment_data(experiment_data_3, overwrite=False)

    assert set(meas_ctrl.experiment_data.parameters.keys()) == {
        "param_b",
        "param_c",
        "param_d",
    }
    assert meas_ctrl.experiment_data.param_b() == experiment_data_3["param_b"]["value"]
    assert meas_ctrl.experiment_data.param_c() == experiment_data_2["param_c"]["value"]
    assert meas_ctrl.experiment_data.param_d() == experiment_data_3["param_d"]["value"]

    # Clear all experiment_data
    meas_ctrl.clear_experiment_data()

    assert meas_ctrl.experiment_data.parameters == {}


def test_repr_new_and_closed():
    meas_ctrl = MeasurementControl("a_meas_ctrl")
    assert repr(meas_ctrl)
    meas_ctrl.close()
    assert repr(meas_ctrl)
    meas_ctrl.close()


def make_settable_set(batched_mask: Sequence[bool]):
    settables = []
    for i, m in enumerate(batched_mask):
        par = ManualParameter(name=f"x{i}", label=f"X{i}", unit="s")
        par.batched = m
        settables.append(par)
    return settables


@pytest.fixture(scope="module")
def setpoints_iterative():
    return (np.array([0, 1, 2, 3]), np.array([4, 5]), np.array([-1, -2]))


@pytest.fixture(scope="module")
def setpoints_batched():
    base_batched = [1, 2, 6]
    return (
        np.array(base_batched),
        np.array(base_batched) * 2,
        np.array(base_batched) * 3,
    )


def test_grid_setpoints_mixed_simple_reversed(setpoints_iterative, setpoints_batched):
    # Most simple case reversed order
    batched_mask = [True, False]
    settables = make_settable_set(batched_mask)
    it_i = iter(setpoints_iterative)
    it_b = iter(setpoints_batched)
    setpoints = [(next(it_b) if m else next(it_i)) for m in batched_mask]
    gridded = grid_setpoints(setpoints, settables=settables)
    expected = np.column_stack(
        [
            np.tile(setpoints_batched[0], len(setpoints_iterative[0])),
            np.repeat(setpoints_iterative[0], len(setpoints_batched[0])),
        ]
    ).T
    np.testing.assert_array_equal(gridded, expected)


def test_grid_setpoints_mixed_two_batched(setpoints_iterative, setpoints_batched):
    # Several batched settables
    batched_mask = [False, True, True]
    settables = make_settable_set(batched_mask)
    it_i = iter(setpoints_iterative)
    it_b = iter(setpoints_batched)
    setpoints = [(next(it_b) if m else next(it_i)) for m in batched_mask]
    gridded = grid_setpoints(setpoints, settables=settables)
    expected = np.column_stack(
        [
            np.repeat(
                setpoints_iterative[0],
                len(setpoints_batched[0]) * len(setpoints_batched[0]),
            ),
            np.tile(
                setpoints_batched[0],
                len(setpoints_iterative[0]) * len(setpoints_batched[1]),
            ),
            np.tile(
                np.repeat(setpoints_batched[1], len(setpoints_batched[0])),
                len(setpoints_iterative[0]),
            ),
        ]
    ).T
    np.testing.assert_array_equal(gridded, expected)


def test_grid_setpoints_mixed_two_batched_two_iterative(
    setpoints_iterative, setpoints_batched
):
    # Several batched settables and several iterative settables
    batched_mask = [False, True, False, True]
    settables = make_settable_set(batched_mask)
    settables[-1].batch_size = 2
    it_i = iter(setpoints_iterative)
    it_b = iter(setpoints_batched)
    setpoints = [(next(it_b) if m else next(it_i)) for m in batched_mask]
    gridded = grid_setpoints(setpoints, settables=settables)
    expected = np.column_stack(
        [
            np.tile(
                np.repeat(
                    setpoints_iterative[0],
                    len(setpoints_batched[1]) * len(setpoints_batched[0]),
                ),
                len(setpoints_iterative[1]),
            ),
            np.tile(
                np.repeat(setpoints_batched[0], len(setpoints_batched[1])),
                len(setpoints_iterative[0]) * len(setpoints_iterative[1]),
            ),
            np.repeat(
                setpoints_iterative[1],
                len(setpoints_batched[0])
                * len(setpoints_batched[1])
                * len(setpoints_iterative[0]),
            ),
            np.tile(
                setpoints_batched[1],
                len(setpoints_iterative[0])
                * len(setpoints_iterative[1])
                * len(setpoints_batched[0]),
            ),
        ]
    ).T
    np.testing.assert_array_equal(gridded, expected)


def test_grid_setpoints():
    x = np.arange(5)
    y = np.linspace(-1, 1, 3)

    sp = grid_setpoints([x, y])
    assert sp[0].all() == np.tile(np.arange(5), 3).all()
    assert sp[1].all() == np.repeat(y, 5).all()

    z = np.linspace(100, 200, 2)
    sp = grid_setpoints([x, y, z])
    assert all(e in sp[0] for e in x)
    assert all(e in sp[1] for e in y)
    assert all(e in sp[2] for e in z)


def test_typed_settables(meas_ctrl, parameters):
    times = np.linspace(0, 5, 20)
    atts = list(range(0, 60, 10))
    att_settable = ManualParameter(
        "out0_att",
        label="Output 0 attenuation",
        unit="dB",
        vals=vals.Multiples(2, min_value=0, max_value=60),
        set_parser=int,
        get_parser=int,
    )

    meas_ctrl.settables([parameters.t, att_settable])
    meas_ctrl.setpoints_grid([times, atts])

    meas_ctrl.gettables(parameters.sig)
    # Should not raise TypeError
    _ = meas_ctrl.run()


def test_typed_settables_batched(meas_ctrl):
    times = list(range(20))
    freqs = list(range(1, 11))
    setpoints = [times, freqs]
    meas_ctrl.setpoints_grid(setpoints)

    strict_t = ManualParameter(
        "time",
        unit="s",
        vals=vals.Arrays(valid_types=[int]),
    )
    strict_freq = ManualParameter(
        "frequency",
        unit="Hz",
        vals=vals.Ints(),
    )
    meas_ctrl.settables([strict_t, strict_freq])

    # Using the same gettable for test purposes
    def cosine_model():
        return cosine_function(
            strict_t(), amplitude=1, frequency=strict_freq(), phase=0
        )

    sig = Parameter(name="sig", label="Signal level", unit="V", get_cmd=cosine_model)
    meas_ctrl.gettables([sig, sig])

    strict_t.batched = True
    strict_freq.batched = False

    sig.batch_size = len(times)
    sig.batched = True

    # Should not raise TypeError
    _ = meas_ctrl.run("iterative-outer-loop-with-inner-batched-2D")


def test_print_progress_no_setpoints(meas_ctrl_empty, mocker):
    mocker.patch(
        "quantify.measurement.control.MeasurementControl._get_fracdone",
        side_effect=[0],
    )
    with pytest.raises(
        ValueError, match="No setpoints available, progress cannot be defined"
    ):
        meas_ctrl_empty.print_progress()


def test_get_idn(meas_ctrl):
    assert meas_ctrl.get("IDN") == {
        "vendor": "Quantify",
        "model": f"{meas_ctrl.__module__}.{meas_ctrl.__class__.__name__}",
        "serial": meas_ctrl.name,
        "firmware": _quantify_version,
    }


@pytest.fixture
def setup_instrument_and_channels():
    dummy_instrument = DummyInstrument()
    channel_list = [
        DummyChannel(dummy_instrument, "channel0", "channel0"),
        DummyChannel(dummy_instrument, "channel1", "channel1"),
    ]
    ct = ChannelTuple(
        dummy_instrument,
        "dummy_channels",
        chan_type=DummyChannel,
        chan_list=channel_list,
    )
    dummy_instrument.add_submodule("gizmos", ct)
    measurement_control = MeasurementControl("measurement_control")
    return channel_list, dummy_instrument, measurement_control


def test_channel_tuple_integration_with_measurement_control(
    setup_instrument_and_channels,
):
    channel_list, dummy_instrument, measurement_control = setup_instrument_and_channels
    measurement_control.settables(channel_list[0].temperature)
    measurement_control.gettables(dummy_instrument.dac1)
    measurement_control.setpoints(np.linspace(20.0, 24.0, 5))
    measurement_control.run(save_data=False)


def test_run_in_thread(meas_ctrl, parameters):
    # Run measurement control in separate thread and check
    # if no exception raised.
    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(np.array([0, 1, 2, 3]))
    meas_ctrl.gettables(parameters.sig)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(meas_ctrl.run)
        future.result()  # This re-raises the exception


@pytest.fixture
def myhandler(mocker):
    h = mocker.Mock()
    prev = signal.signal(signal.SIGINT, h)
    yield h
    signal.signal(signal.SIGINT, prev)


def test_clean_deinstall_of_interrupt_handler(meas_ctrl, parameters, myhandler):
    meas_ctrl.settables(parameters.t)
    meas_ctrl.setpoints(np.array([0, 1, 2, 3]))
    meas_ctrl.gettables(parameters.sig)
    meas_ctrl.run()
    assert signal.getsignal(signal.SIGINT) == myhandler


@pytest.mark.parametrize("num_channels, real_imag", [(1, True), (2, False), (10, True)])
def test_process_acquired_data(meas_ctrl, num_channels: int, real_imag: bool):
    # arrange
    mock_number = 4815 + 162342j
    mock_results = np.array([mock_number], dtype=np.complex64)
    mock_dataset = Dataset(
        {
            i: (
                [f"acq_index_{i}"],
                mock_results * i,
                {"acq_protocol": "SSBIntegrationComplex"},
            )
            for i in range(num_channels)
        }
    )

    # act
    processed_data = meas_ctrl._process_acquired_data(mock_dataset, False, real_imag)

    def transform_complex(c: complex) -> tuple:
        if real_imag:
            return (c.real, c.imag)
        else:
            return (abs(c), np.angle(c, deg=True))

    expected_data: tuple = tuple(
        np.array([transform_complex(mock_number * i)[elem]], dtype=np.float32)
        for i in range(num_channels)
        for elem in [0, 1]
    )

    # assert
    np.testing.assert_array_almost_equal(processed_data, expected_data, decimal=5)


def test_process_acquired_data_thresholded_acq(meas_ctrl):
    mock_number = 0.66
    mock_results = np.array([mock_number], dtype=np.float64)
    mock_dataset = Dataset(
        {
            1: (
                ["acq_index_1"],
                mock_results,
                {"acq_protocol": "ThresholdedAcquisition"},
            )
        }
    )

    processed_data = meas_ctrl._process_acquired_data(mock_dataset, False, False)

    expected_data = [np.array([mock_number], dtype=np.float64)]

    np.testing.assert_array_almost_equal(processed_data, expected_data, decimal=5)


@pytest.mark.parametrize(
    "x_batched,y_batched",
    [(True, False), (False, True), (True, True)],
)
def test_run_adaptive_batched_mode(
    meas_ctrl, dummy_batched_parabola, x_batched: bool, y_batched: bool
):
    dummy_batched_parabola.x.batched = x_batched
    dummy_batched_parabola.y.batched = y_batched

    # Configure validators such that non-batched settables will raise an exception if
    # they are set to an array
    multitype_val = vals.MultiType(vals.Numbers(), vals.Arrays())
    dummy_batched_parabola.x.vals = vals.Numbers() if not x_batched else multitype_val
    dummy_batched_parabola.y.vals = vals.Numbers() if not y_batched else multitype_val

    meas_ctrl.settables([dummy_batched_parabola.x, dummy_batched_parabola.y])
    meas_ctrl.gettables(dummy_batched_parabola.parabola)

    npts = (10, 20)
    max_iterations = 2
    af_pars = {
        "adaptive_function": custom_adaptive_batched,
        "npts": npts,
        "max_iterations": max_iterations,
    }
    dset = meas_ctrl.run_adaptive("adaptive_batched", af_pars)

    assert set(dset.coords) == {"x0", "x1"}
    assert set(dset.data_vars) == {"y0"}
    expected_size = npts[0] * npts[1] * max_iterations
    assert dset.sizes["dim_0"] == expected_size


@pytest.fixture
def tqdm_spy(monkeypatch):
    """Record every progress bar the measurement control creates."""
    spy = Mock(side_effect=control_module.tqdm)
    monkeypatch.setattr(control_module, "tqdm", spy)
    return spy


@pytest.mark.parametrize("verbose_batched", [True, False])
def test_run_adaptive_batched_verbose_batched_controls_progress_bar(
    meas_ctrl, dummy_batched_parabola, tqdm_spy, capsys, verbose_batched: bool
):
    dummy_batched_parabola.x.batched = True
    dummy_batched_parabola.y.batched = True
    meas_ctrl.verbose(True)
    meas_ctrl.settables([dummy_batched_parabola.x, dummy_batched_parabola.y])
    meas_ctrl.gettables(dummy_batched_parabola.parabola)

    max_iterations = 2
    af_pars = {
        "adaptive_function": custom_adaptive_batched,
        "npts": (10, 20),
        "max_iterations": max_iterations,
    }
    meas_ctrl.run_adaptive("adaptive_batched", af_pars, verbose_batched=verbose_batched)

    # Every batched sub-run reaches 100 % and closes its bar, so the next sub-run
    # makes a new one.
    assert tqdm_spy.call_count == (max_iterations if verbose_batched else 0)

    out = capsys.readouterr().out
    if verbose_batched:
        # Each batched sub-run prints its summary of the settables.
        assert out.count("Batched settable(s):") == max_iterations
    else:
        # Only the adaptive progress is printed: one "." per sub-run.
        assert out == "Running adaptively..." + "\n" + "." * max_iterations


def test_run_adaptive_batched_silent_when_not_verbose(
    meas_ctrl, dummy_batched_parabola, tqdm_spy, capsys
):
    dummy_batched_parabola.x.batched = True
    dummy_batched_parabola.y.batched = True
    meas_ctrl.verbose(False)
    meas_ctrl.settables([dummy_batched_parabola.x, dummy_batched_parabola.y])
    meas_ctrl.gettables(dummy_batched_parabola.parabola)

    af_pars = {
        "adaptive_function": custom_adaptive_batched,
        "npts": (10, 20),
        "max_iterations": 2,
    }
    meas_ctrl.run_adaptive("adaptive_batched", af_pars, verbose_batched=False)

    tqdm_spy.assert_not_called()
    assert capsys.readouterr().out == ""  # No output


def test_run_adaptive_silent_when_not_verbose(meas_ctrl, capsys, tqdm_spy):
    meas_ctrl.verbose(False)
    x = ManualParameter("x", initial_value=1.0, unit="V")
    y = ManualParameter("y", initial_value=1.0, unit="V")
    meas_ctrl.settables([x, y])
    meas_ctrl.gettables(Parameter("z", unit="V", get_cmd=lambda: x() ** 2 + y() ** 2))
    af_pars = {
        "adaptive_function": optimize.minimize,
        "x0": [1.0, 1.0],
        "method": "Nelder-Mead",
        "options": {"maxfev": 10},
    }
    meas_ctrl.run_adaptive("adaptive_silent", af_pars)

    tqdm_spy.assert_not_called()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("batched", [False, True])
def test_progress_callback_without_verbose_shows_no_progress_bar(
    meas_ctrl, parameters, capsys, tqdm_spy, batched: bool
):
    progress = []
    meas_ctrl.verbose(False)
    meas_ctrl.on_progress_callback(progress.append)

    _setup_toggle_measurement(meas_ctrl, parameters, batched=batched)
    meas_ctrl.run()

    # The callback still reports progress, but no progress bar is shown.
    assert progress, "on_progress_callback was never called"
    assert progress[-1] == 100
    tqdm_spy.assert_not_called()
    assert not hasattr(meas_ctrl, "pbar")
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("return_all", [True, False])
@pytest.mark.parametrize("is_batched", [True, False])
@pytest.mark.parametrize("nr_data_vars", [1, 3])
@pytest.mark.parametrize("batch_size", [10, 32])
def test_adaptive_reshape_return_data(
    return_all: bool, is_batched: bool, nr_data_vars: int, batch_size: int
):
    """Test the reshaping of the returned data of adaptive runs."""
    # Create a dummy dataset with some data variables
    orig_shape_per_var = (1,) if not is_batched else (batch_size,)
    dummy_dataset = Dataset(
        data_vars={
            f"y{i}": ("dim_0", np.random.random(orig_shape_per_var))
            for i in range(nr_data_vars)
        }
    )

    reshaped_data = reshape_adaptive_measure_return(
        dummy_dataset, return_all=return_all, is_batched=is_batched
    )

    if is_batched and return_all and nr_data_vars > 1:
        assert np.shape(reshaped_data) == (nr_data_vars, batch_size)
    elif is_batched and (not return_all or nr_data_vars == 1):
        assert np.shape(reshaped_data) == (batch_size,)
    elif not is_batched and return_all:
        assert np.shape(reshaped_data) == (nr_data_vars,)
    else:
        assert np.shape(reshaped_data) == ()


class _BatchedCosine:
    """Batched gettable returning one value per setpoint of ``settable``."""

    name = "sig"
    label = "Signal level"
    unit = "V"
    batched = True

    def __init__(self, settable: ManualParameter) -> None:
        self._settable = settable

    def get(self) -> np.ndarray:
        return np.cos(np.asarray(self._settable()))


def _setup_toggle_measurement(meas_ctrl, parameters, batched: bool) -> None:
    if batched:
        t_batched = ManualParameter("t", initial_value=0, unit="s", label="Time")
        t_batched.batched = True
        meas_ctrl.settables(t_batched)
        meas_ctrl.gettables(_BatchedCosine(t_batched))
    else:
        meas_ctrl.settables(parameters.t)
        meas_ctrl.gettables(parameters.sig)
    meas_ctrl.setpoints(np.linspace(0, 1, 5))


def _experiment_folders() -> list[Path]:
    return sorted(Path(dh.get_datadir()).glob("*/*"))


def _without_tuid(dataset: Dataset) -> Dataset:
    dataset = dataset.copy()
    dataset.attrs = {k: v for k, v in dataset.attrs.items() if k != "tuid"}
    return dataset


@pytest.mark.parametrize("batched", [False, True])
def test_run_return_dataset_v2_false_matches_default(
    meas_ctrl_empty, parameters, batched: bool
):
    # Fresh instance: run_adaptive leaves _plot_info set, which leaks into the next
    # run() on a shared instance and would make the two runs differ.
    _setup_toggle_measurement(meas_ctrl_empty, parameters, batched)

    default = meas_ctrl_empty.run("v2_toggle_default")
    explicit = meas_ctrl_empty.run("v2_toggle_default", return_dataset_v2=False)

    xr.testing.assert_identical(_without_tuid(default), _without_tuid(explicit))


def test_return_dataset_v2_is_not_a_qcodes_parameter(meas_ctrl):
    # A qcodes parameter would end up in the saved snapshot of every run.
    assert "return_dataset_v2" not in meas_ctrl.parameters


@pytest.mark.parametrize("batched", [False, True])
def test_run_return_dataset_v2_false_works_after_attach_plotmon(
    meas_ctrl_empty, parameters, batched: bool
):
    # attach_plotmon() replaces meas_ctrl._init by MeasurementClient._init(name), so
    # run() has to call _init with the experiment name only.
    ui_tool = Mock(spec=UITool)
    meas_ctrl_empty.attach_plotmon(ui_tool)
    _setup_toggle_measurement(meas_ctrl_empty, parameters, batched)

    meas_ctrl_empty.run("v2_plotmon_default")
    meas_ctrl_empty.run("v2_plotmon_explicit", return_dataset_v2=False)

    assert ui_tool.callback.called


def test_run_adaptive_return_dataset_v2_false_works_after_attach_plotmon(
    meas_ctrl_empty, parameters
):
    ui_tool = Mock(spec=UITool)
    meas_ctrl_empty.attach_plotmon(ui_tool)
    _setup_toggle_measurement(meas_ctrl_empty, parameters, batched=False)

    meas_ctrl_empty.run_adaptive(
        "v2_plotmon_adaptive",
        {"adaptive_function": lambda measure, **_: measure(0.5)},
        return_dataset_v2=False,
    )

    assert ui_tool.callback.called


def _spy_on_return_dataset_v2(meas_ctrl, step_name, seen):
    """Wrap a private acquisition step, recording the flag it finds when called."""
    step = getattr(meas_ctrl, step_name)

    def spy(*args, **kwargs):
        seen.append(meas_ctrl._return_dataset_v2)
        return step(*args, **kwargs)

    return spy


@pytest.mark.parametrize(
    ("adaptive", "batched", "steps"),
    [
        (False, False, ["_init", "_run_iterative", "_iterative_set_and_get"]),
        (False, True, ["_init", "_run_batched"]),
        (True, False, ["_init", "_iterative_set_and_get"]),
        (True, True, ["_init", "_run_batched"]),
    ],
    ids=["run-iterative", "run-batched", "adaptive-iterative", "adaptive-batched"],
)
def test_acquisition_steps_find_the_flag_stored_by_run(
    meas_ctrl_empty, parameters, monkeypatch, adaptive: bool, batched: bool, steps
):
    # The private steps take no return_dataset_v2 argument. run() and run_adaptive()
    # store the flag on the instance and every step reads it from there.
    _setup_toggle_measurement(meas_ctrl_empty, parameters, batched)
    seen = {step: [] for step in steps}
    for step in steps:
        spy = _spy_on_return_dataset_v2(meas_ctrl_empty, step, seen[step])
        monkeypatch.setattr(meas_ctrl_empty, step, spy)
    # Start from a stale True so that False can only come from run() storing it.
    meas_ctrl_empty._return_dataset_v2 = True

    if adaptive:

        def adaptive_function(measure, **_):
            measure(np.array([0.0, 0.5]) if batched else 0.5)

        meas_ctrl_empty.run_adaptive(
            "v2_flag_adaptive",
            {"adaptive_function": adaptive_function},
            return_dataset_v2=False,
        )
    else:
        meas_ctrl_empty.run("v2_flag_run", return_dataset_v2=False)

    for step, flags in seen.items():
        assert flags, f"{step} was never called"
        assert not any(flags), f"{step} found a stale return_dataset_v2=True"


# Dataset v2 from a run: return_dataset_v2=True. The gettables below return their
# acquisition as a dataset, like a ScheduleGettable made with return_xarray=True.


def _acquisition(channel, values, protocol="SSBIntegrationComplex"):
    dim = f"acq_index_{channel}"
    return Dataset(
        {
            channel: xr.DataArray(
                np.asarray(values, dtype=complex),
                dims=[dim],
                coords={dim: np.arange(len(values))},
                attrs={"acq_protocol": protocol},
            )
        }
    )


class _AcquisitionGettable:
    """Acquires ``scale * (1 + 2j) * read()`` on one acquisition channel.

    ``read`` gives the real value, or the batch of real values, to scale. With the
    protocol ``"TriggerCount"`` the values are real, as counts are. With
    ``interrupt_at`` the call with that number sends a keyboard interrupt, like
    pressing ``ctrl`` + ``c`` during a run. ``before_get`` is called with the number
    of each call before the data is acquired.
    """

    def __init__(
        self,
        read,
        *,
        channel=0,
        name="sig",
        scale=1,
        batched=False,
        real_imag=True,
        protocol="SSBIntegrationComplex",
        interrupt_at=None,
        before_get=None,
    ):
        # Like a ScheduleGettable, the legacy dataset gets one variable for the real
        # and one for the imaginary part of a complex channel, and one for a count.
        parts = ["count"] if protocol == "TriggerCount" else ["I", "Q"]
        self.name = [f"{name}_{part}" for part in parts]
        self.label = [f"Signal {part}" for part in parts]
        self.unit = ["V"] * len(parts)
        self.batched = batched
        self.real_imag = real_imag
        self.channel = channel
        self._protocol = protocol
        self._read = read
        self._scale = scale
        self._interrupt_at = interrupt_at
        self._before_get = before_get
        self.n_calls = 0

    def get(self):
        self.n_calls += 1
        if self._before_get is not None:
            self._before_get(self.n_calls)
        if self.n_calls == self._interrupt_at:
            signal.raise_signal(signal.SIGINT)
        values = np.atleast_1d(self._read()) * self._scale
        if self._protocol != "TriggerCount":
            values = values * (1 + 2j)
        return _acquisition(self.channel, values, self._protocol)


class _SequenceGettable:
    """Acquires the next ``size`` values of ``values`` at every call, as v * (1+1j)."""

    name = ["seq_I", "seq_Q"]
    label = ["Sequence I", "Sequence Q"]
    unit = ["V", "V"]
    real_imag = True

    def __init__(self, values, size, *, batched):
        # A list of sizes gives the number of values of each call, again and again.
        self._values = iter(values)
        self._sizes = itertools.cycle(size if isinstance(size, list) else [size])
        self.batched = batched

    def get(self):
        chunk = [next(self._values) for _ in range(next(self._sizes))]
        return _acquisition(0, np.array(chunk) * (1 + 1j))


def _time_parameter(*, batched, batch_size=None):
    t = ManualParameter("t", initial_value=0, unit="s", label="Time")
    t.batched = batched
    if batch_size is not None:
        t.batch_size = batch_size
    return t


def _setup_v2_measurement(meas_ctrl, *, batched, batch_size=None, n_points=5):
    t = _time_parameter(batched=batched, batch_size=batch_size)
    meas_ctrl.settables(t)
    meas_ctrl.gettables(_AcquisitionGettable(t, batched=batched))
    meas_ctrl.setpoints(np.linspace(0, 1, n_points))


def _record_writes(meas_ctrl, monkeypatch):
    """Record the first point and the number of points of every write."""
    writes = []
    write = meas_ctrl._write_acquisitions_v2

    def spy(acquisitions, first_point, n_points, **kwargs):
        writes.append((first_point, n_points))
        return write(acquisitions, first_point, n_points, **kwargs)

    monkeypatch.setattr(meas_ctrl, "_write_acquisitions_v2", spy)
    return writes


def _record_last_writes_at_updates(meas_ctrl, monkeypatch):
    """Record ``meas_ctrl._last_write`` at every update."""
    seen = []
    update = meas_ctrl._update

    def spy(*args, **kwargs):
        seen.append(meas_ctrl._last_write)
        return update(*args, **kwargs)

    monkeypatch.setattr(meas_ctrl, "_update", spy)
    return seen


@pytest.mark.parametrize(
    ("batched", "batch_size"), [(False, None), (True, None), (True, 2)]
)
def test_run_return_dataset_v2_sweep(meas_ctrl_empty, batched, batch_size):
    _setup_v2_measurement(meas_ctrl_empty, batched=batched, batch_size=batch_size)
    expected = np.linspace(0, 1, 5)

    dataset = meas_ctrl_empty.run("v2_sweep", return_dataset_v2=True)

    assert dataset is meas_ctrl_empty._dataset
    assert dataset.sizes["mc_point"] == 5
    assert "dim_0" not in dataset.sizes
    # One value per point, in batched and in iterative mode (one acquisition per
    # point has no acquisition index dimension).
    assert dataset["0"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["x0"].values, expected)
    np.testing.assert_allclose(dataset["0"].values.reshape(-1), expected * (1 + 2j))
    assert dataset["0"].attrs == {
        "acq_protocol": "SSBIntegrationComplex",
        "acq_channel": 0,
        "long_name": "Voltage 0",
        "units": "V",
        "real_imag": True,
    }
    assert dataset["x0"].attrs["units"] == "s"
    assert dataset.attrs["name"] == "v2_sweep"
    assert TUID.is_valid(dataset.tuid)


@pytest.mark.parametrize("batched", [False, True])
def test_run_return_dataset_v2_saves_the_dataset_that_it_returns(
    meas_ctrl_empty, batched
):
    _setup_v2_measurement(meas_ctrl_empty, batched=batched)

    dataset = meas_ctrl_empty.run("v2_saved", return_dataset_v2=True)

    loaded = dh.load_dataset(dataset.tuid)
    assert loaded.attrs["name"] == "v2_saved"
    assert dict(loaded.sizes) == dict(dataset.sizes)
    for name in dataset.variables:
        np.testing.assert_array_equal(loaded[name].values, dataset[name].values)
    assert loaded["0"].attrs["acq_channel"] == 0


def _setup_v2_measurement_with_gettable(meas_ctrl, **gettable_kwargs):
    t = _time_parameter(batched=False)
    gettable = _AcquisitionGettable(t, batched=False, **gettable_kwargs)
    meas_ctrl.settables(t)
    meas_ctrl.gettables(gettable)
    meas_ctrl.setpoints(np.linspace(0, 1, 5))
    return gettable


@pytest.mark.parametrize("real_imag", [True, False])
def test_run_return_dataset_v2_adds_real_imag_to_the_channel_attributes(
    meas_ctrl_empty, real_imag
):
    _setup_v2_measurement_with_gettable(meas_ctrl_empty, real_imag=real_imag)

    dataset = meas_ctrl_empty.run("v2_real_imag", return_dataset_v2=True)

    assert dataset["0"].attrs["real_imag"] == real_imag
    assert isinstance(dataset["0"].attrs["real_imag"], bool)


def test_run_return_dataset_v2_leaves_real_imag_out_without_the_attribute(
    meas_ctrl_empty,
):
    gettable = _setup_v2_measurement_with_gettable(meas_ctrl_empty)
    del gettable.real_imag

    dataset = meas_ctrl_empty.run("v2_no_real_imag", return_dataset_v2=True)

    assert "real_imag" not in dataset["0"].attrs


@pytest.mark.parametrize("real_imag", [True, False])
def test_run_return_dataset_v2_real_imag_survives_saving(meas_ctrl_empty, real_imag):
    _setup_v2_measurement_with_gettable(meas_ctrl_empty, real_imag=real_imag)

    dataset = meas_ctrl_empty.run("v2_saved_real_imag", return_dataset_v2=True)

    loaded = dh.load_dataset(dataset.tuid)
    assert isinstance(loaded["0"].attrs["real_imag"], np.bool_)
    assert loaded["0"].attrs["real_imag"] == real_imag


def test_run_return_dataset_v2_grid_sweep_with_two_settables(meas_ctrl_empty):
    t = _time_parameter(batched=False)
    amp = ManualParameter("amp", initial_value=0, unit="V", label="Amplitude")
    amp.batched = False
    meas_ctrl_empty.settables([t, amp])
    meas_ctrl_empty.gettables(_AcquisitionGettable(lambda: t() + 10 * amp()))
    meas_ctrl_empty.setpoints_grid([np.array([0.0, 1.0, 2.0]), np.array([0.0, 1.0])])

    dataset = meas_ctrl_empty.run("v2_grid", return_dataset_v2=True)

    x0, x1 = dataset["x0"].values, dataset["x1"].values
    assert dataset.sizes["mc_point"] == 6
    assert set(zip(x0, x1)) == {(a, b) for a in (0.0, 1.0, 2.0) for b in (0.0, 1.0)}
    np.testing.assert_allclose(dataset["0"].values, (x0 + 10 * x1) * (1 + 2j))
    assert dataset["x1"].attrs["units"] == "V"
    # The plot information of the sweep is kept as attributes, like in the legacy one.
    assert dataset.attrs["grid_2d"]


def test_run_return_dataset_v2_grid_sweep_is_the_same_for_a_second_run(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=False)
    amp = ManualParameter("amp", initial_value=0, unit="V", label="Amplitude")
    amp.batched = False
    meas_ctrl_empty.settables([t, amp])
    meas_ctrl_empty.gettables(_AcquisitionGettable(lambda: t() + 10 * amp()))
    meas_ctrl_empty.setpoints_grid([np.array([0.0, 1.0, 2.0]), np.array([0.0, 1.0])])

    first = meas_ctrl_empty.run("v2_grid_first", return_dataset_v2=True)
    second = meas_ctrl_empty.run("v2_grid_second", return_dataset_v2=True)

    for dataset in (first, second):
        assert dataset.attrs["grid_2d"]
        assert (dataset.attrs["xlen"], dataset.attrs["ylen"]) == (3, 2)


@pytest.mark.parametrize(("batched", "size"), [(False, 1), (True, 2)])
def test_run_return_dataset_v2_soft_average(meas_ctrl_empty, batched, size):
    t = _time_parameter(batched=batched, batch_size=2 if batched else None)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_SequenceGettable(range(1, 9), size, batched=batched))
    meas_ctrl_empty.setpoints(np.arange(4.0))

    dataset = meas_ctrl_empty.run("v2_soft_avg", soft_avg=2, return_dataset_v2=True)

    # The second loop measures 5, 6, 7 and 8, after 1, 2, 3 and 4 in the first loop.
    np.testing.assert_allclose(
        dataset["0"].values.reshape(-1), np.array([3, 4, 5, 6]) * (1 + 1j)
    )


def test_run_return_dataset_v2_two_gettables(meas_ctrl_empty):
    t = _time_parameter(batched=False)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(
        [
            _AcquisitionGettable(t, channel=0, name="a"),
            _AcquisitionGettable(t, channel=1, name="b", scale=2),
        ]
    )
    meas_ctrl_empty.setpoints(np.arange(3.0))

    dataset = meas_ctrl_empty.run("v2_two_gettables", return_dataset_v2=True)

    assert list(dataset.data_vars) == ["0", "1"]
    np.testing.assert_allclose(dataset["1"].values, 2 * dataset["0"].values)
    np.testing.assert_allclose(dataset["0"].values, np.arange(3.0) * (1 + 2j))


def test_run_return_dataset_v2_rejects_two_gettables_on_the_same_channel(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=False)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(
        [_AcquisitionGettable(t, name="a"), _AcquisitionGettable(t, name="b")]
    )
    meas_ctrl_empty.setpoints(np.arange(3.0))

    with pytest.raises(ValueError, match=r"Channel 0.*gettables 1 and 2"):
        meas_ctrl_empty.run("v2_same_channel", return_dataset_v2=True)


def test_run_return_dataset_v2_needs_gettables_that_return_a_dataset(
    meas_ctrl_empty, parameters
):
    meas_ctrl_empty.settables(parameters.t)
    meas_ctrl_empty.gettables(parameters.sig)
    meas_ctrl_empty.setpoints(np.arange(3.0))

    with pytest.raises(
        TypeError, match=r"Gettable 1.*xarray\.Dataset.*return_xarray=True"
    ):
        meas_ctrl_empty.run("v2_no_dataset", return_dataset_v2=True)


class _ArrayGettable:
    """A gettable with ``real_imag`` that returns a NumPy array, not a dataset."""

    name = ["arr_I", "arr_Q"]
    label = ["Array I", "Array Q"]
    unit = ["V", "V"]
    real_imag = True

    def __init__(self, *, batched):
        self.batched = batched

    def get(self):
        return np.arange(4.0) if self.batched else np.array([1.0])


@pytest.mark.parametrize("batched", [False, True])
def test_run_return_dataset_v2_needs_gettables_with_real_imag_that_return_a_dataset(
    meas_ctrl_empty, batched
):
    meas_ctrl_empty.settables(_time_parameter(batched=batched))
    meas_ctrl_empty.gettables(_ArrayGettable(batched=batched))
    meas_ctrl_empty.setpoints(np.arange(4.0))

    with pytest.raises(
        TypeError, match=r"Gettable 1.*ndarray.*xarray\.Dataset.*return_xarray=True"
    ):
        meas_ctrl_empty.run("v2_array_real_imag", return_dataset_v2=True)


def test_run_return_dataset_v2_without_saving(meas_ctrl_empty):
    _setup_v2_measurement(meas_ctrl_empty, batched=False)
    folders_before = _experiment_folders()

    dataset = meas_ctrl_empty.run(
        "v2_not_saved", save_data=False, return_dataset_v2=True
    )

    assert _experiment_folders() == folders_before
    assert dataset["0"].notnull().all()


def test_run_after_a_dataset_v2_run_returns_the_legacy_dataset(meas_ctrl_empty):
    _setup_v2_measurement(meas_ctrl_empty, batched=False)
    meas_ctrl_empty.run("v2_first", return_dataset_v2=True)

    legacy = meas_ctrl_empty.run("legacy_second")

    assert "dim_0" in legacy.sizes
    assert "mc_point" not in legacy.sizes
    assert "y0" in legacy


def test_measurement_description_after_a_dataset_v2_run(meas_ctrl_empty):
    _setup_v2_measurement(meas_ctrl_empty, batched=False)
    dataset = meas_ctrl_empty.run("v2_description", return_dataset_v2=True)

    description = meas_ctrl_empty.measurement_description()

    assert description["name"] == "v2_description"
    assert description["acquired_dataset"] == {"tuid": dataset.tuid}
    assert description["setpoints_shape"] == (5, 1)


@pytest.mark.parametrize(
    ("batched", "batch_size", "expected"),
    [
        (False, None, [(0, 1), (1, 1), (2, 1), (3, 1), (4, 1)]),
        (True, 2, [(0, 2), (2, 2), (4, 1)]),
        (True, None, [(0, 5)]),
    ],
)
def test_run_return_dataset_v2_records_the_points_of_every_write(
    meas_ctrl_empty, monkeypatch, batched, batch_size, expected
):
    _setup_v2_measurement(meas_ctrl_empty, batched=batched, batch_size=batch_size)
    writes = _record_writes(meas_ctrl_empty, monkeypatch)
    seen_at_updates = _record_last_writes_at_updates(meas_ctrl_empty, monkeypatch)

    meas_ctrl_empty.run("v2_writes", return_dataset_v2=True)

    assert writes == expected
    # Every update comes after exactly one write and sees it.
    assert seen_at_updates == expected
    assert meas_ctrl_empty._last_write == expected[-1]


def _measure_points(points, results):
    """An adaptive function that measures the given points one by one."""

    def adaptive_function(measure, **_):
        results.extend(measure(point) for point in points)

    return adaptive_function


def _measure_batches(batches, results):
    """An adaptive function that measures the given batches of points."""

    def adaptive_function(measure, **_):
        results.extend(measure(batch) for batch in batches)

    return adaptive_function


@pytest.mark.parametrize("return_all", [False, True])
def test_run_adaptive_return_dataset_v2_iterative(meas_ctrl_empty, return_all):
    t = _time_parameter(batched=False)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(
        [
            _AcquisitionGettable(t, channel=0, name="a"),
            _AcquisitionGettable(t, channel=1, name="b", scale=2),
        ]
    )
    points = [0.1, 0.2, 0.3]
    legacy_results, v2_results = [], []

    meas_ctrl_empty.run_adaptive(
        "legacy",
        {"adaptive_function": _measure_points(points, legacy_results)},
        return_all_gettables=return_all,
    )
    dataset = meas_ctrl_empty.run_adaptive(
        "v2",
        {"adaptive_function": _measure_points(points, v2_results)},
        return_all_gettables=return_all,
        return_dataset_v2=True,
    )

    # The adaptive function gets the same numbers as in a legacy run.
    np.testing.assert_array_equal(v2_results, legacy_results)
    # The last x values are there although they are only written while measuring.
    assert dataset.sizes["mc_point"] == 3
    np.testing.assert_array_equal(dataset["x0"].values, points)
    np.testing.assert_allclose(dataset["0"].values, np.array(points) * (1 + 2j))
    np.testing.assert_allclose(dataset["1"].values, np.array(points) * 2 * (1 + 2j))


def test_run_adaptive_return_dataset_v2_batched(meas_ctrl_empty):
    t = _time_parameter(batched=True)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_AcquisitionGettable(t, batched=True))
    batches = [np.array([0.1, 0.2]), np.array([0.3, 0.4, 0.5])]
    legacy_results, v2_results = [], []

    meas_ctrl_empty.run_adaptive(
        "legacy", {"adaptive_function": _measure_batches(batches, legacy_results)}
    )
    dataset = meas_ctrl_empty.run_adaptive(
        "v2",
        {"adaptive_function": _measure_batches(batches, v2_results)},
        return_dataset_v2=True,
    )

    for v2_result, legacy_result in zip(v2_results, legacy_results, strict=True):
        np.testing.assert_array_equal(v2_result, legacy_result)
    points = np.concatenate(batches)
    assert dataset["0"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["x0"].values, points)
    np.testing.assert_allclose(dataset["0"].values, points * (1 + 2j))


def _adaptive_numbers_after_a_soft_average_run(meas_ctrl, *, return_dataset_v2):
    """What the adaptive function gets after an earlier run with ``soft_avg=2``.

    That run leaves the soft average at 2, so every batch of the adaptive run is
    measured twice. Every acquisition has another value, so the average of the two
    loops is not the value of one of them.
    """
    t = _time_parameter(batched=True, batch_size=100)
    calls = itertools.count(1)
    meas_ctrl.settables(t)
    meas_ctrl.gettables(
        _AcquisitionGettable(lambda: t() + 100 * next(calls), batched=True)
    )
    meas_ctrl.setpoints(np.arange(4.0))
    meas_ctrl.run("earlier_run", soft_avg=2)
    results = []
    meas_ctrl.run_adaptive(
        "adaptive",
        {"adaptive_function": _measure_batches([np.arange(3.0)], results)},
        return_dataset_v2=return_dataset_v2,
    )
    return results[0]


def test_run_adaptive_return_dataset_v2_averages_the_numbers_of_repeated_loops(
    meas_ctrl_empty,
):
    legacy = _adaptive_numbers_after_a_soft_average_run(
        meas_ctrl_empty, return_dataset_v2=False
    )
    v2 = _adaptive_numbers_after_a_soft_average_run(
        meas_ctrl_empty, return_dataset_v2=True
    )

    assert legacy.shape == (3,)
    np.testing.assert_array_equal(v2, legacy)


def test_run_adaptive_return_dataset_v2_grows_and_trims_the_dataset(meas_ctrl_empty):
    t = _time_parameter(batched=False)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_AcquisitionGettable(t))
    # More points than the dataset has room for at the start.
    points = np.linspace(0, 1, 70)

    dataset = meas_ctrl_empty.run_adaptive(
        "v2_grow",
        {"adaptive_function": _measure_points(points, [])},
        return_dataset_v2=True,
    )

    assert dataset.sizes["mc_point"] == 70
    np.testing.assert_array_equal(dataset["x0"].values, points)
    np.testing.assert_allclose(dataset["0"].values, points * (1 + 2j))
    assert dh.load_dataset(dataset.tuid).sizes["mc_point"] == 70


def test_run_adaptive_return_dataset_v2_keeps_the_last_point_of_an_interrupted_run(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=False)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_AcquisitionGettable(t, interrupt_at=3))
    points = [0.0, 0.1, 0.2, 0.3, 0.4]

    with pytest.raises(KeyboardInterrupt):
        meas_ctrl_empty.run_adaptive(
            "v2_interrupted",
            {"adaptive_function": _measure_points(points, [])},
            return_dataset_v2=True,
        )

    # The interrupt is signaled while the third point is measured. That point is
    # finished and kept, like in a legacy run.
    dataset = meas_ctrl_empty._dataset
    assert dataset.sizes["mc_point"] == 3
    np.testing.assert_array_equal(dataset["x0"].values, points[:3])
    assert dataset["0"].notnull().all()
    assert dh.load_dataset(dataset.tuid).sizes["mc_point"] == 3


def test_run_adaptive_return_dataset_v2_records_the_points_of_every_write(
    meas_ctrl_empty, monkeypatch
):
    _setup_v2_measurement(meas_ctrl_empty, batched=False)
    writes = _record_writes(meas_ctrl_empty, monkeypatch)

    meas_ctrl_empty.run_adaptive(
        "v2_writes",
        {"adaptive_function": _measure_points([0.1, 0.2, 0.3], [])},
        return_dataset_v2=True,
    )

    assert writes == [(0, 1), (1, 1), (2, 1)]


def test_run_adaptive_return_dataset_v2_batched_records_the_points_of_every_write(
    meas_ctrl_empty, monkeypatch
):
    t = _time_parameter(batched=True)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_AcquisitionGettable(t, batched=True))
    writes = _record_writes(meas_ctrl_empty, monkeypatch)
    batches = [np.array([0.1, 0.2]), np.array([0.3, 0.4, 0.5])]

    meas_ctrl_empty.run_adaptive(
        "v2_batched_writes",
        {"adaptive_function": _measure_batches(batches, [])},
        return_dataset_v2=True,
    )

    assert writes == [(0, 2), (2, 3)]


class _PlotmonSpy(Instrument):
    """Stands in for the instrument that ``instr_plotmon`` refers to."""

    def __init__(self, name):
        super().__init__(name)
        self.update = Mock()


@pytest.fixture
def plotmon_spy():
    spy = _PlotmonSpy("plotmon_spy")
    yield spy
    spy.close()


def test_run_return_dataset_v2_with_plotmon_sends_messages_without_warning(
    meas_ctrl_empty,
):
    ui_tool = Mock(spec=UITool)
    meas_ctrl_empty.attach_plotmon(ui_tool)
    _setup_v2_measurement(meas_ctrl_empty, batched=False)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        dataset = meas_ctrl_empty.run("v2_plotmon", return_dataset_v2=True)

    assert dataset.sizes["mc_point"] == 5
    assert not [w for w in caught if "live plotting" in str(w.message).lower()]
    ui_tool.callback.assert_called()


def test_run_adaptive_return_dataset_v2_with_plotmon_sends_messages_without_warning(
    meas_ctrl_empty,
):
    ui_tool = Mock(spec=UITool)
    meas_ctrl_empty.attach_plotmon(ui_tool)
    _setup_v2_measurement(meas_ctrl_empty, batched=False)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        meas_ctrl_empty.run_adaptive(
            "v2_plotmon_adaptive",
            {"adaptive_function": _measure_points([0.1, 0.2], [])},
            return_dataset_v2=True,
        )

    assert not [w for w in caught if "live plotting" in str(w.message).lower()]
    ui_tool.callback.assert_called()


def test_run_return_dataset_v2_does_not_tell_the_old_plotmon_about_the_dataset(
    meas_ctrl_empty, plotmon_spy
):
    _setup_v2_measurement(meas_ctrl_empty, batched=False)
    meas_ctrl_empty.instr_plotmon(plotmon_spy.name)

    with pytest.warns(UserWarning, match="(?i)live plotting") as record:
        meas_ctrl_empty.run("v2_old_plotmon", return_dataset_v2=True)

    plotmon_spy.update.assert_not_called()
    assert "attach_plotmon" in str(record[0].message)
    assert record[0].filename == __file__  # points at the caller of run()


def test_run_tells_the_old_plotmon_about_the_dataset(meas_ctrl_empty, plotmon_spy):
    # The control for the test above: the legacy run does call the old Plotmon.
    _setup_v2_measurement(meas_ctrl_empty, batched=False)
    meas_ctrl_empty.instr_plotmon(plotmon_spy.name)

    dataset = meas_ctrl_empty.run("legacy_old_plotmon")

    plotmon_spy.update.assert_called_once_with(tuid=dataset.tuid)


def test_run_return_dataset_v2_does_not_warn_without_live_plotting(meas_ctrl_empty):
    _setup_v2_measurement(meas_ctrl_empty, batched=False)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        meas_ctrl_empty.run("v2_no_warning", return_dataset_v2=True)

    assert not [w for w in caught if "live plotting" in str(w.message).lower()]


@pytest.mark.parametrize("return_all", [False, True])
def test_run_adaptive_return_dataset_v2_call_longer_than_the_batch_size(
    meas_ctrl_empty, monkeypatch, return_all
):
    # One measure() call of 5 points runs as three batches of 2, 2 and 1 point.
    t = _time_parameter(batched=True, batch_size=2)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(
        [
            _AcquisitionGettable(t, channel=0, name="a", batched=True),
            _AcquisitionGettable(t, channel=1, name="b", scale=2, batched=True),
        ]
    )
    points = np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    legacy_results, v2_results = [], []

    meas_ctrl_empty.run_adaptive(
        "legacy",
        {"adaptive_function": _measure_batches([points], legacy_results)},
        return_all_gettables=return_all,
    )
    writes = _record_writes(meas_ctrl_empty, monkeypatch)
    dataset = meas_ctrl_empty.run_adaptive(
        "v2",
        {"adaptive_function": _measure_batches([points], v2_results)},
        return_all_gettables=return_all,
        return_dataset_v2=True,
    )

    # The adaptive function gets the numbers of all three batches, as in a legacy run.
    np.testing.assert_array_equal(v2_results[0], legacy_results[0])
    assert writes == [(0, 2), (2, 2), (4, 1)]
    np.testing.assert_array_equal(dataset["x0"].values, points)
    np.testing.assert_allclose(dataset["0"].values, points * (1 + 2j))
    np.testing.assert_allclose(dataset["1"].values, points * 2 * (1 + 2j))


def test_run_adaptive_return_dataset_v2_batched_interrupt_keeps_the_written_points(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=True, batch_size=2)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_AcquisitionGettable(t, batched=True, interrupt_at=2))
    points = np.array([0.1, 0.2, 0.3, 0.4, 0.5])

    with pytest.raises(KeyboardInterrupt):
        meas_ctrl_empty.run_adaptive(
            "v2_interrupted_batched",
            {"adaptive_function": _measure_batches([points], [])},
            return_dataset_v2=True,
        )

    # The interrupt is signaled while the second batch is measured. The two batches
    # that were measured are kept, in the dataset and in the saved file.
    dataset = meas_ctrl_empty._dataset
    assert dataset.sizes["mc_point"] == 4
    np.testing.assert_array_equal(dataset["x0"].values, points[:4])
    np.testing.assert_allclose(dataset["0"].values, points[:4] * (1 + 2j))
    assert dh.load_dataset(dataset.tuid).sizes["mc_point"] == 4


def test_run_adaptive_return_dataset_v2_batched_setpoints_are_there_before_the_batches(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=True, batch_size=2)
    points = np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    seen = {}

    def before_get(n_call):
        if n_call == 2:
            seen["x0"] = meas_ctrl_empty._dataset["x0"].values[:5].copy()

    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(
        _AcquisitionGettable(t, batched=True, before_get=before_get)
    )

    meas_ctrl_empty.run_adaptive(
        "v2_setpoints_first",
        {"adaptive_function": _measure_batches([points], [])},
        return_dataset_v2=True,
    )

    # When the second batch is measured, the first one is written, and the setpoints
    # of all five points are already in the dataset.
    np.testing.assert_array_equal(seen["x0"], points)


@pytest.mark.parametrize("batched", [False, True])
@pytest.mark.parametrize("return_all", [False, True])
def test_run_adaptive_return_dataset_v2_gives_floats_for_counts(
    meas_ctrl_empty, batched, return_all
):
    # A count is an unsigned integer. The legacy dataset holds floats, and a function
    # that negates or subtracts numbers must not get values that wrap around.
    t = _time_parameter(batched=batched)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(
        _AcquisitionGettable(t, batched=batched, protocol="TriggerCount")
    )
    measure = _measure_batches if batched else _measure_points
    points = [np.array([5.0, 15.0])] if batched else [5.0, 15.0]
    legacy_results, v2_results = [], []

    meas_ctrl_empty.run_adaptive(
        "legacy",
        {"adaptive_function": measure(points, legacy_results)},
        return_all_gettables=return_all,
    )
    meas_ctrl_empty.run_adaptive(
        "v2",
        {"adaptive_function": measure(points, v2_results)},
        return_all_gettables=return_all,
        return_dataset_v2=True,
    )

    for v2_result, legacy_result in zip(v2_results, legacy_results, strict=True):
        assert np.asarray(v2_result).dtype == np.asarray(legacy_result).dtype
        assert np.asarray(v2_result).dtype == np.float64
        np.testing.assert_array_equal(v2_result, legacy_result)


def test_run_adaptive_return_dataset_v2_follows_real_imag_of_the_gettable(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=False)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_AcquisitionGettable(t, real_imag=False))
    points = [0.5, 1.0]
    legacy_results, v2_results = [], []

    meas_ctrl_empty.run_adaptive(
        "legacy", {"adaptive_function": _measure_points(points, legacy_results)}
    )
    meas_ctrl_empty.run_adaptive(
        "v2",
        {"adaptive_function": _measure_points(points, v2_results)},
        return_dataset_v2=True,
    )

    # The magnitude of the acquired value, and not its real part.
    np.testing.assert_array_equal(v2_results, legacy_results)
    np.testing.assert_allclose(v2_results, np.abs(np.array(points) * (1 + 2j)))


def test_adaptive_values_v2_without_collected_numbers_raises(meas_ctrl_empty):
    # Outside of a measure() call of an adaptive dataset v2 run nothing is collected.
    assert meas_ctrl_empty._latest_numbers is None

    with pytest.raises(RuntimeError, match="numbers of the latest measure"):
        meas_ctrl_empty._adaptive_values_v2(return_all=False, is_batched=False)


def test_run_return_dataset_v2_lazy_set(meas_ctrl_empty):
    class CountingSettable:
        name = "t"
        label = "Time"
        unit = "s"
        batched = False

        def __init__(self):
            self.value = 0.0
            self.n_sets = 0

        def set(self, value):
            self.value = value
            self.n_sets += 1

    settable = CountingSettable()
    setpoints = np.array([0.0, 0.0, 1.0, 1.0])
    meas_ctrl_empty.settables(settable)
    meas_ctrl_empty.gettables(_AcquisitionGettable(lambda: settable.value))
    meas_ctrl_empty.setpoints(setpoints)

    dataset = meas_ctrl_empty.run("v2_lazy", lazy_set=True, return_dataset_v2=True)

    # The settable is set for the first point and when the setpoint changes.
    assert settable.n_sets == 2
    np.testing.assert_array_equal(dataset["x0"].values, setpoints)
    np.testing.assert_allclose(dataset["0"].values, setpoints * (1 + 2j))


def test_run_return_dataset_v2_soft_average_with_a_short_last_batch(meas_ctrl_empty):
    # Five points in batches of 2, 2 and 1, measured twice.
    t = _time_parameter(batched=True, batch_size=2)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_SequenceGettable(range(1, 11), [2, 2, 1], batched=True))
    meas_ctrl_empty.setpoints(np.arange(5.0))

    dataset = meas_ctrl_empty.run(
        "v2_soft_avg_short", soft_avg=2, return_dataset_v2=True
    )

    np.testing.assert_allclose(
        dataset["0"].values, np.array([3.5, 4.5, 5.5, 6.5, 7.5]) * (1 + 1j)
    )


def test_run_return_dataset_v2_batched_gettable_may_return_all_points_left_in_the_sweep(
    meas_ctrl_empty, monkeypatch
):
    t = _time_parameter(batched=True, batch_size=4)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_SequenceGettable(range(10), 10, batched=True))
    meas_ctrl_empty.setpoints(np.linspace(0, 1, 10))
    writes = _record_writes(meas_ctrl_empty, monkeypatch)

    dataset = meas_ctrl_empty.run("v2_all_points_left", return_dataset_v2=True)

    assert writes == [(0, 10)]
    assert dataset.sizes["mc_point"] == 10
    np.testing.assert_allclose(dataset["0"].values, np.arange(10) * (1 + 1j))


def test_run_return_dataset_v2_batched_asks_for_tags_for_another_number_of_values(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=True, batch_size=4)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_SequenceGettable(range(3), 3, batched=True))
    meas_ctrl_empty.setpoints(np.linspace(0, 1, 10))

    with pytest.raises(ValueError, match="Tag your values"):
        meas_ctrl_empty.run("v2_asks_for_tags", return_dataset_v2=True)


def _amp_and_time_sweep(meas_ctrl, gettable):
    """Sweep an iterative outer settable ``amp`` and a batched ``t`` over 5 points."""
    amp = ManualParameter("amp", initial_value=0, unit="V", label="Amplitude")
    meas_ctrl.settables([amp, _time_parameter(batched=True)])
    meas_ctrl.gettables(gettable)
    meas_ctrl.setpoints_grid([np.array([1.0, 2.0]), np.linspace(0, 1, 5)])


def test_run_return_dataset_v2_batched_in_an_iterative_group_refuses_more_points(
    meas_ctrl_empty,
):
    _amp_and_time_sweep(meas_ctrl_empty, _SequenceGettable(range(10), 10, batched=True))

    with pytest.raises(ValueError, match="Tag your values"):
        meas_ctrl_empty.run("v2_group_too_many", return_dataset_v2=True)


def test_run_return_dataset_v2_batched_iterative_settable_one_group_per_call(
    meas_ctrl_empty, monkeypatch
):
    _amp_and_time_sweep(meas_ctrl_empty, _SequenceGettable(range(10), 5, batched=True))
    writes = _record_writes(meas_ctrl_empty, monkeypatch)

    dataset = meas_ctrl_empty.run("v2_one_group", return_dataset_v2=True)

    assert dataset.sizes["mc_point"] == 10
    np.testing.assert_array_equal(dataset["x0"].values, [1.0] * 5 + [2.0] * 5)
    np.testing.assert_allclose(dataset["0"].values, np.arange(10) * (1 + 1j))
    assert writes == [(0, 5), (5, 5)]


class _TaggedGettable:
    """Acquires two values per setpoint ``v`` of ``t``: ``v`` and ``10 * v``.

    The values carry the coordinate ``t`` (the name of the settable) and a
    ``quadrature``, like the acquisitions of a gettable that tags its values.
    """

    name = ["tagged_I", "tagged_Q"]
    label = ["Tagged I", "Tagged Q"]
    unit = ["V", "V"]
    real_imag = True

    def __init__(self, t, *, batched, quadrature=(0.0, 1.0)):
        self._t = t
        self.batched = batched
        self._quadrature = np.asarray(quadrature)

    def get(self):
        setpoints = np.atleast_1d(self._t())
        values = np.stack([setpoints, 10 * setpoints], axis=1).reshape(-1)
        dim = "acq_index_0"
        return _acquisition(0, values).assign_coords(
            t=(dim, np.repeat(setpoints, 2)),
            quadrature=(dim, np.tile(self._quadrature, len(setpoints))),
        )


def test_run_return_dataset_v2_batched_groups_the_values_of_a_tag_like_an_iterative_run(
    meas_ctrl_empty,
):
    datasets = {}
    for batched in (False, True):
        t = _time_parameter(batched=batched)
        meas_ctrl_empty.settables(t)
        meas_ctrl_empty.gettables(_TaggedGettable(t, batched=batched))
        meas_ctrl_empty.setpoints(np.linspace(0, 1, 4))
        datasets[batched] = meas_ctrl_empty.run(
            f"v2_tagged_{batched}", return_dataset_v2=True
        )

    iterative, batched = datasets[False], datasets[True]
    for dataset in (iterative, batched):
        assert dataset["0"].dims == ("mc_point", "acq_index_0")
    np.testing.assert_allclose(batched["0"].values, iterative["0"].values)
    np.testing.assert_array_equal(batched["quadrature"], iterative["quadrature"])
    np.testing.assert_array_equal(batched["t"], iterative["t"])


@pytest.mark.parametrize("batched", [False, True])
def test_run_return_dataset_v2_stores_a_text_label_once_and_selects_by_it(
    meas_ctrl_empty, batched
):
    t = _time_parameter(batched=batched)
    meas_ctrl_empty.settables(t)
    # The instrument coordinator gives text as an object array.
    labels = np.array(["X", "Y"], dtype=object)
    meas_ctrl_empty.gettables(_TaggedGettable(t, batched=batched, quadrature=labels))
    meas_ctrl_empty.setpoints(np.linspace(0, 1, 4))

    dataset = meas_ctrl_empty.run("v2_text_label", return_dataset_v2=True)

    assert dataset["quadrature"].dims == ("acq_index_0",)
    assert dataset["quadrature"].values.tolist() == ["X", "Y"]
    # sel works on the returned dataset without set_xindex.
    x_values = dataset.sel(quadrature="X")["0"].values
    y_values = dataset.sel(quadrature="Y")["0"].values
    np.testing.assert_allclose(x_values, np.linspace(0, 1, 4))
    np.testing.assert_allclose(y_values, 10 * x_values)
    # The saved file keeps the label and has no index.
    loaded = dh.load_dataset(dataset.tuid)
    assert loaded["quadrature"].values.tolist() == ["X", "Y"]
    assert "quadrature" not in loaded.indexes


def test_run_return_dataset_v2_soft_average_with_all_points_left(meas_ctrl_empty):
    t = _time_parameter(batched=True, batch_size=4)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_SequenceGettable(range(20), 10, batched=True))
    meas_ctrl_empty.setpoints(np.linspace(0, 1, 10))

    dataset = meas_ctrl_empty.run(
        "v2_soft_avg_all_left", soft_avg=2, return_dataset_v2=True
    )

    values = np.arange(10)
    np.testing.assert_allclose(
        dataset["0"].values, (values + (values + 10)) / 2 * (1 + 1j)
    )


def test_run_adaptive_return_dataset_v2_batched_still_needs_one_value_per_point(
    meas_ctrl_empty,
):
    t = _time_parameter(batched=True)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(
        _AcquisitionGettable(lambda: np.repeat(t(), 2), batched=True)
    )
    batches = [np.array([0.1, 0.2, 0.3])]

    with pytest.raises(ValueError, match=r"values, but the batch has") as error:
        meas_ctrl_empty.run_adaptive(
            "v2_adaptive_twice",
            {"adaptive_function": _measure_batches(batches, [])},
            return_dataset_v2=True,
        )

    assert "Tag your values" not in str(error.value)


def test_run_return_dataset_v2_after_an_adaptive_run_uses_the_batch_rule_again(
    meas_ctrl_empty, monkeypatch
):
    t = _time_parameter(batched=True, batch_size=4)
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_AcquisitionGettable(t, batched=True))
    meas_ctrl_empty.run_adaptive(
        "v2_adaptive_first",
        {"adaptive_function": _measure_batches([np.array([0.1, 0.2])], [])},
        return_dataset_v2=True,
    )
    meas_ctrl_empty.settables(t)
    meas_ctrl_empty.gettables(_SequenceGettable(range(10), 10, batched=True))
    meas_ctrl_empty.setpoints(np.linspace(0, 1, 10))
    writes = _record_writes(meas_ctrl_empty, monkeypatch)

    dataset = meas_ctrl_empty.run("v2_sweep_second", return_dataset_v2=True)

    # Only the sweep rule accepts all the points left, an adaptive run does not.
    assert writes == [(0, 10)]
    np.testing.assert_allclose(dataset["0"].values, np.arange(10) * (1 + 1j))


def _setpoint_columns(*columns):
    return np.stack([np.asarray(column, dtype=float) for column in columns], axis=1)


@pytest.mark.parametrize(
    ("batched", "columns", "expected"),
    [
        pytest.param(
            [True],
            [np.arange(10)],
            {0: 10, 3: 7, 9: 1},
            id="no-iterative-settable",
        ),
        pytest.param(
            [False, True],
            [[1] * 5 + [2] * 5, np.arange(10)],
            {0: 5, 2: 3, 5: 5, 7: 3, 9: 1},
            id="one-outer-settable",
        ),
        pytest.param(
            [False, False, True],
            [[0] * 4 + [1] * 6, [0] * 6 + [1] * 4, np.arange(10)],
            {0: 4, 4: 2, 6: 4, 9: 1},
            id="two-iterative-settables-that-change-at-different-points",
        ),
        pytest.param(
            [True, False],
            [np.arange(10), [0] * 3 + [1] * 7],
            {0: 3, 2: 1, 3: 7, 9: 1},
            id="iterative-settable-after-the-batched-one",
        ),
    ],
)
def test_points_left_in_group(meas_ctrl_empty, batched, columns, expected):
    parameters = []
    for index, is_batched in enumerate(batched):
        parameter = ManualParameter(f"s{index}", initial_value=0, unit="V")
        parameter.batched = is_batched
        parameters.append(parameter)
    meas_ctrl_empty.settables(parameters)
    meas_ctrl_empty.setpoints(_setpoint_columns(*columns))

    found = {
        first_point: meas_ctrl_empty._points_left_in_group(first_point)
        for first_point in expected
    }

    assert found == expected


class _TwoTagGettable:
    """Acquires ``t + 10 * u`` twice for each point, tagged with ``t`` and ``u``.

    The acquisitions come in reverse order, so that only the tags tell the point.
    """

    name = ["two_tags_I", "two_tags_Q"]
    label = ["Two tags I", "Two tags Q"]
    unit = ["V", "V"]
    real_imag = True
    batched = True

    def __init__(self, t, u):
        self._t = t
        self._u = u

    def get(self):
        t_values = np.atleast_1d(self._t())
        u_values = np.atleast_1d(self._u())
        dim = "acq_index_0"
        tags = {"t": np.repeat(t_values, 2)[::-1], "u": np.repeat(u_values, 2)[::-1]}
        return _acquisition(0, tags["t"] + 10 * tags["u"]).assign_coords(
            t=(dim, tags["t"]), u=(dim, tags["u"])
        )


def test_run_return_dataset_v2_batched_tags_two_settables(meas_ctrl_empty):
    t = _time_parameter(batched=True, batch_size=4)
    u = ManualParameter("u", initial_value=0, unit="V")
    u.batched = True
    u.batch_size = 4
    meas_ctrl_empty.settables([t, u])
    meas_ctrl_empty.gettables(_TwoTagGettable(t, u))
    meas_ctrl_empty.setpoints_grid([np.arange(3.0), np.arange(4.0) + 1])

    dataset = meas_ctrl_empty.run("v2_two_tags", return_dataset_v2=True)

    assert dataset.sizes["mc_point"] == 12
    assert dataset["0"].dims == ("mc_point", "acq_index_0")
    expected = dataset["x0"].values + 10 * dataset["x1"].values
    np.testing.assert_allclose(dataset["0"].values.real, np.stack([expected] * 2, 1))
