# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name  # in order to keep the fixture in the same file
from collections.abc import Iterable

import numpy as np
import pytest
from pytest import approx
from qcodes import ManualParameter
from scipy import optimize
import xarray as xr

from quantify.analysis import optimization_analysis as oa
import quantify.data.handling as dh
from quantify.data.types import TUID
from quantify.measurement import MeasurementControl
from tests.fixtures.data import *  # noqa: F403

tuid_list = [TUID("20210419-170747-902-9c5a05")]
offset_list = [[0.0008868002631485698, 0.006586920009126688]]
POWER = -118.08462066650391


@pytest.fixture(scope="session", autouse=True)
def analyses(tmp_test_data_dir: str) -> list:
    """
    Used to run the analysis a single time and run unit tests against the created
    analysis object.
    """
    dh.set_datadir(tmp_test_data_dir)
    analyses = [oa.OptimizationAnalysis(tuid=tuid).run() for tuid in tuid_list]

    return analyses


def test_figures_generated(analyses: Iterable) -> None:
    """
    Test that the right figures get created.
    """
    for analysis in analyses:
        assert set(analysis.figs_mpl.keys()) == {
            "Line plot Sequencer 0 offset for AWG path 0. vs iteration",
            "Line plot Sequencer 0 offset for AWG path 1. vs iteration",
            "Line plot Signalhound Power vs iteration",
        }


def test_quantities_of_interest(analyses: Iterable) -> None:
    """
    Test that the optimization returns the correct values
    """
    for analysis, offset in zip(analyses, offset_list):
        assert set(analysis.quantities_of_interest.keys()) == {
            "sequencer0_offset_awg_path0",
            "sequencer0_offset_awg_path1",
            "SignalHound_fixed_frequency",
            "plot_msg",
        }

        assert isinstance(
            analysis.quantities_of_interest["sequencer0_offset_awg_path0"], float
        )
        assert isinstance(
            analysis.quantities_of_interest["sequencer0_offset_awg_path1"], float
        )
        assert isinstance(
            analysis.quantities_of_interest["SignalHound_fixed_frequency"], float
        )
        # Tests that the optimal values are correct
        assert analysis.quantities_of_interest["sequencer0_offset_awg_path0"] == approx(
            offset[0], rel=0.05
        )
        assert analysis.quantities_of_interest["sequencer0_offset_awg_path1"] == approx(
            offset[1], rel=0.05
        )
        assert analysis.quantities_of_interest["SignalHound_fixed_frequency"] == approx(
            POWER, rel=0.05
        )


# Dataset v2.


@pytest.fixture(autouse=True)
def raise_on_analysis_error(monkeypatch):
    # run() only logs the error of a step and returns. With this variable it raises,
    # so an error in a step fails the test.
    monkeypatch.setenv("RAISE_ON_ANALYSIS_ERROR", "1")


def _floats(quantities_of_interest):
    return {k: v for k, v in quantities_of_interest.items() if k != "plot_msg"}


def test_optimization_of_a_dataset_v2_equals_the_optimization_of_the_legacy_dataset(
    analyses, tmp_test_data_v2_dir
):
    legacy = analyses[0]

    analysis = oa.OptimizationAnalysis(tuid=tuid_list[0]).run()

    assert dh.is_dataset_v2(analysis.dataset)
    assert set(analysis.figs_mpl) == set(legacy.figs_mpl)
    # A dataset v2 does not have the name of the gettable, so the optimum of y is named
    # after the channel, as the variable y0 of the legacy dataset is.
    legacy_dataset = dh._to_legacy_dataset(analysis.dataset)
    assert legacy_dataset.y0.attrs["name"] == "Signalhound Power"
    qoi = _floats(analysis.quantities_of_interest)
    legacy_qoi = _floats(legacy.quantities_of_interest)
    assert qoi.pop("Signalhound Power") == approx(
        legacy_qoi.pop("SignalHound_fixed_frequency"), rel=1e-9
    )
    assert qoi == approx(legacy_qoi, rel=1e-9)
    # The text for the figures does not depend on the format.
    assert (
        analysis.quantities_of_interest["plot_msg"]
        == legacy.quantities_of_interest["plot_msg"]
    )


@pytest.mark.parametrize("real_imag", [True, False])
def test_optimization_of_a_complex_channel_uses_the_real_part_or_the_magnitude(
    tmp_test_data_dir, real_imag
):
    dh.set_datadir(tmp_test_data_dir)
    x_values = np.linspace(-1, 1, 41)
    channel = (x_values - 0.5) ** 2 + 3j * (x_values + 0.5) ** 2
    # The real part and the magnitude have their minimum at another point.
    assert np.argmin(channel.real) != np.argmin(np.abs(channel))
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="s")],
        [x_values],
        experiment_attrs={"name": "complex optimum"},
    )
    dataset["0"] = (("mc_point",), channel, {"units": "A", "real_imag": real_imag})
    expected = channel.real if real_imag else np.abs(channel)
    name = "Channel 0 I" if real_imag else "Channel 0 Magnitude"

    analysis = oa.OptimizationAnalysis(tuid=dataset.tuid, dataset=dataset).run()

    qoi = analysis.quantities_of_interest
    assert qoi["x"] == approx(x_values[np.argmin(expected)])
    assert qoi[name] == approx(expected.min())
    assert set(qoi) == {"x", name, "plot_msg"}
    # A figure for x and for both real variables of the channel.
    other = "Channel 0 Q" if real_imag else "Channel 0 Phase"
    assert set(analysis.figs_mpl) == {
        "Line plot x vs iteration",
        f"Line plot {name} vs iteration",
        f"Line plot {other} vs iteration",
    }
    # The unit of the channel.
    assert "A" in qoi["plot_msg"]


@pytest.fixture
def meas_ctrl(tmp_path, tmp_test_data_dir):
    dh.set_datadir(str(tmp_path))
    meas_ctrl = MeasurementControl(name="meas_ctrl_optimization")
    yield meas_ctrl
    meas_ctrl.close()
    dh.set_datadir(str(tmp_test_data_dir))


class _ComplexCost:
    """A gettable that acquires the cost ``(x - 1)^2 + (y + 2)^2 + 1 + 2j * cost``."""

    name = ["cost_I", "cost_Q"]
    label = ["Cost I", "Cost Q"]
    unit = ["V", "V"]
    batched = False
    real_imag = True

    def __init__(self, x, y):
        self._x = x
        self._y = y

    def get(self):
        cost = (self._x() - 1) ** 2 + (self._y() + 2) ** 2 + 1
        channel = xr.DataArray(
            [cost * (1 + 2j)],
            dims=["acq_index_0"],
            coords={"acq_index_0": [0]},
            attrs={"acq_protocol": "SSBIntegrationComplex"},
        )
        return xr.Dataset({0: channel})


def test_optimization_of_an_adaptive_run_with_dataset_v2_equals_the_legacy_run(
    meas_ctrl,
):
    x = ManualParameter("x", unit="V")
    y = ManualParameter("y", unit="V")
    meas_ctrl.settables([x, y])
    meas_ctrl.gettables(_ComplexCost(x, y))
    adaptive_pars = {
        "adaptive_function": optimize.minimize,
        "x0": [0.0, 0.0],
        "method": "Nelder-Mead",
    }
    legacy_dataset = meas_ctrl.run_adaptive("legacy", adaptive_pars)
    dataset = meas_ctrl.run_adaptive("v2", adaptive_pars, return_dataset_v2=True)

    legacy = oa.OptimizationAnalysis(
        dataset=legacy_dataset, tuid=legacy_dataset.tuid
    ).run()
    analysis = oa.OptimizationAnalysis(dataset=dataset, tuid=dataset.tuid).run()

    assert dh.is_dataset_v2(analysis.dataset)
    qoi = _floats(analysis.quantities_of_interest)
    legacy_qoi = _floats(legacy.quantities_of_interest)
    assert set(qoi) == {"x", "y", "Voltage 0 I"}
    assert set(legacy_qoi) == {"x", "y", "cost_I"}
    assert qoi["Voltage 0 I"] == approx(legacy_qoi.pop("cost_I"))
    assert qoi.pop("Voltage 0 I") == approx(1, abs=1e-3)
    assert qoi == approx(legacy_qoi)
    assert qoi["x"] == approx(1, abs=1e-2)
    assert qoi["y"] == approx(-2, abs=1e-2)
    assert len(analysis.figs_mpl) == len(legacy.figs_mpl) == 4


def test_optimization_leaves_out_a_coordinate_that_is_not_a_settable(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    x_values = np.linspace(-1, 1, 21)
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="s")],
        [x_values],
        experiment_attrs={"name": "extra coordinate"},
    )
    dataset["0"] = (("mc_point",), (x_values - 0.5) ** 2, {"units": "A"})
    # The acquisition of a gettable can have coordinates of its own, which are stored
    # along mc_point, as for example amp in an acquisition with tags.
    dataset = dataset.assign_coords(amp=("mc_point", np.full(x_values.size, 0.3)))

    analysis = oa.OptimizationAnalysis(tuid=dataset.tuid, dataset=dataset).run()

    qoi = analysis.quantities_of_interest
    assert set(qoi) == {"x", "Channel 0", "plot_msg"}
    assert qoi["x"] == approx(0.5, abs=0.05)
    assert set(analysis.figs_mpl) == {
        "Line plot x vs iteration",
        "Line plot Channel 0 vs iteration",
    }


def test_optimization_of_a_legacy_dataset_uses_all_its_coordinates(tmp_test_data_dir):
    # A legacy dataset that MeasurementControl makes has only settables as
    # coordinates, so the analysis uses every coordinate of a legacy dataset, whatever
    # its name is.
    dh.set_datadir(tmp_test_data_dir)
    values = np.linspace(-1, 1, 21)
    dataset = xr.Dataset(
        {
            "y0": (
                "dim_0",
                (values - 0.5) ** 2,
                {"name": "cost", "long_name": "Cost", "units": "A"},
            )
        },
        coords={
            "x0": ("dim_0", values, {"name": "a", "long_name": "A", "units": "V"}),
            "extra": (
                "dim_0",
                values + 1,
                {"name": "extra", "long_name": "Extra", "units": "V"},
            ),
        },
        attrs={"tuid": dh.gen_tuid(), "name": "legacy with extra coordinate"},
    )

    analysis = oa.OptimizationAnalysis(tuid=dataset.tuid, dataset=dataset).run()

    qoi = analysis.quantities_of_interest
    assert set(qoi) == {"a", "extra", "cost", "plot_msg"}
    assert set(analysis.figs_mpl) == {
        "Line plot A vs iteration",
        "Line plot Extra vs iteration",
        "Line plot Cost vs iteration",
    }
