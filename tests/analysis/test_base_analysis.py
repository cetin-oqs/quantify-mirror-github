# pylint: disable=invalid-name # disabled because of capital SI in module name
# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
from concurrent.futures import Future
import os
from pathlib import Path
from shutil import rmtree
from unittest.mock import MagicMock

from jsonschema import ValidationError
import lmfit
import numpy as np
import pytest
from qcodes import ManualParameter
import xarray as xr

from quantify.analysis import base_analysis as ba
import quantify.data.handling as dh
from tests.fixtures.data import *  # noqa: F403

TUID_1D_1PLOT = "20200430-170837-001-315f36"
TUID_1D_2PLOTS = "20210118-202044-211-58ddb0"
TUID_1D_ALLXY = "20210331-133734-718-aa9c83"
# TUID_2D_2PLOTS = "20210126-162726-170-de4f78"
TUID_2D_2PLOTS = "20210227-172939-723-53d82c"
TUID_2D_CYCLIC = "20210227-172939-723-53d82c"
TUID_DUMMY_INSTRUMENT_SNAPSHOT = "20210319-094728-327-69b211"

# disable figure saving for all analyses for performance
ba.settings["mpl_fig_formats"] = []


# pylint: disable=attribute-defined-outside-init
class DummyAnalysisSubclassRaisesA(ba.BasicAnalysis):
    def run(self):
        self.var = False
        self.execute_analysis_steps()
        return self

    def run_fitting(self):
        raise ValueError("Dummy exception!")

    def save_quantities_of_interest(self):
        super().save_quantities_of_interest()
        # Flag method was executed
        self.var = True


# pylint: disable=attribute-defined-outside-init
# pylint: disable=too-few-public-methods
class DummyAnalysisSubclassArgs(ba.BasicAnalysis):
    def run(self, var=None):
        # pylint: disable=arguments-differ
        if var:
            self.var = var
        self.execute_analysis_steps()
        return self


# pylint: disable=too-few-public-methods
class LinearFitAnalysis(ba.BaseAnalysis):
    """
    Fits a straight line to a large synthetic dataset, so that saving the
    resulting fit result (JSON-serializing its large data/residual arrays) is
    slow enough to reliably observe whether the calling thread was blocked
    waiting for that save.
    """

    n_points = 100_000

    def run_fitting(self) -> None:
        x = np.linspace(0, 1, self.n_points)
        rng = np.random.default_rng(42)
        y = 2.0 * x + 1.0 + rng.normal(scale=0.01, size=self.n_points)

        model = lmfit.models.LinearModel()
        params = model.guess(y, x=x)
        self.fit_results["linear_fit"] = model.fit(y, params, x=x)


def test_pass_options(tmp_test_data_dir):
    """How to change default arguments of the methods in the analysis flow."""
    dh.set_datadir(tmp_test_data_dir)
    a_obj = DummyAnalysisSubclassArgs(tuid=TUID_1D_1PLOT).run(var=7)
    assert a_obj.var == 7


def test_basic_analysis_settings_validation(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = TUID_1D_1PLOT

    with pytest.raises(ValidationError) as excinfo:
        _ = ba.BasicAnalysis(
            tuid=tuid, settings_overwrite={"mpl_fig_formats": "png"}
        ).run()

    assert "'png' is not of type 'array'" in str(excinfo.value)


def test_basic_analysis_skip_figs(caplog, tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_1D_1PLOT
    a_obj = ba.BasicAnalysis(tuid=tuid, plot_figures=False).run()

    tuid = TUID_1D_2PLOTS
    # here we see if figures are created
    ba.settings["mpl_fig_formats"] = [
        "png",
        "svg",
    ]
    a_obj = ba.BasicAnalysis(tuid=tuid, plot_figures=False).run()
    ba.settings["mpl_fig_formats"] = []  # disabled again after running analysis

    exp_dir = dh.locate_experiment_container(a_obj.tuid, dh.get_datadir())  # type: ignore
    assert "analysis_BasicAnalysis" in os.listdir(exp_dir)
    analysis_dir = os.listdir(Path(exp_dir) / "analysis_BasicAnalysis")
    assert "figs_mpl" not in analysis_dir

    log_msgs = [
        "Executing",
        "<bound method BaseAnalysis.extract_data of",
        "<bound method BaseAnalysis.process_data of",
        "<bound method BaseAnalysis.run_fitting of",
        "<bound method BaseAnalysis.analyze_fit_results of",
        "<bound method BaseAnalysis.save_quantities_of_interest of",
    ]

    for log_msg, rec in zip(log_msgs, caplog.records):
        assert log_msg in str(rec.msg)

    # It should create the figs on the fly if you run figs_mpl
    assert set(a_obj.figs_mpl.keys()) == {"Line plot x0-y0", "Line plot x0-y1"}  # type: ignore


def test_basic_analysis(caplog, tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_1D_1PLOT
    a_obj = ba.BasicAnalysis(tuid=tuid).run()

    # test that the right figures get created.
    assert set(a_obj.figs_mpl.keys()) == {"Line plot x0-y0"}  # type: ignore

    tuid = TUID_1D_2PLOTS
    # here we see if figures are created
    ba.settings["mpl_fig_formats"] = [
        "png",
        "svg",
    ]
    a_obj = ba.BasicAnalysis(tuid=tuid).run()
    ba.settings["mpl_fig_formats"] = []  # disabled again after running analysis

    # test that the right figures get created.
    assert set(a_obj.figs_mpl.keys()) == {"Line plot x0-y0", "Line plot x0-y1"}  # type: ignore

    exp_dir = dh.locate_experiment_container(a_obj.tuid, dh.get_datadir())  # type: ignore
    assert "analysis_BasicAnalysis" in os.listdir(exp_dir)
    analysis_dir = os.listdir(Path(exp_dir) / "analysis_BasicAnalysis")
    assert "figs_mpl" in analysis_dir

    log_msgs = [
        "Executing",
        "<bound method BaseAnalysis.extract_data of",
        "<bound method BaseAnalysis.process_data of",
        "<bound method BaseAnalysis.run_fitting of",
        "<bound method BaseAnalysis.analyze_fit_results of",
        "<bound method BaseAnalysis.create_figures of",
        "<bound method BaseAnalysis.adjust_figures of",
        "<bound method BaseAnalysis.save_figures_mpl of",
        "<bound method BaseAnalysis.save_quantities_of_interest of",
    ]

    for log_msg, rec in zip(log_msgs, caplog.records):
        assert log_msg in str(rec.msg)


def test_basic1d_analysis(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_1D_1PLOT
    with pytest.warns(FutureWarning, match="Use `BasicAnalysis`"):
        a_obj = ba.Basic1DAnalysis(tuid=tuid).run()

    # test that the right figures get created.
    assert set(a_obj.figs_mpl.keys()) == {"Line plot x0-y0"}


def test_base_analysis_repr(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_1D_1PLOT
    a_obj = ba.BasicAnalysis(tuid=tuid)
    repr = a_obj.__repr__()
    assert repr == f'{a_obj.name}(tuid="{tuid}", label="{a_obj.label}")'


def test_base_analysis_html_repr(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_1D_1PLOT

    a_obj = ba.BasicAnalysis()
    html_repr = a_obj._repr_html_()
    assert (
        html_repr
        == '<h1>BasicAnalysis</h1><p style="font-family: monospace">TUID: None</p>'
    )

    a_obj = ba.BasicAnalysis(tuid=tuid)
    html_repr = a_obj._repr_html_()
    assert (
        f'<h1>BasicAnalysis</h1><p style="font-family: monospace">TUID: {tuid}</p>'
        in html_repr
    )

    # creating figures needs to be enabled for this to show a figure
    ba.settings["mpl_fig_formats"] = [
        "svg",
    ]

    a_obj = ba.BasicAnalysis(tuid=tuid).run()
    ba.settings["mpl_fig_formats"] = []  # disabled again after running analysis

    html_repr = a_obj._repr_html_()
    assert (
        f'<h1>BasicAnalysis</h1><p style="font-family: monospace">TUID: {tuid}</p>'
        in html_repr
    )

    # Test that "a" figure has been identified and found.
    assert "<svg" in html_repr


def test_basic_analysis_plot_repeated_pnts(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    a_obj = ba.BasicAnalysis(tuid=TUID_1D_ALLXY).run()

    # test that the duplicated setpoints measured are plotted
    assert len(a_obj.axs_mpl["Line plot x0-y0"].lines[0].get_data()[0]) == len(  # type: ignore
        a_obj.dataset.x0  # type: ignore
    )


_V2_X = np.array([0.0, 1.0, 1.0, 2.0])  # a repeated setpoint, like AllXY
_V2_S21 = np.array([1 + 2j, 3 - 1j, -2 + 0.5j, 0.5 + 0.5j])


def _v2_basic_dataset(n_settables=1, **channels):
    """A dataset v2 over _V2_X with the given channels (name=values)."""
    settables = [ManualParameter(f"s{i}", unit="s") for i in range(n_settables)]
    dataset = dh.initialize_dataset_v2(
        settables, [_V2_X] * n_settables, experiment_attrs={"name": "v2 test"}
    )
    for name, values in channels.items():
        dims = ["mc_point", f"acq_index_{name}"][: np.ndim(values)]
        dataset[name] = (dims, values, {"long_name": name, "units": "V"})
    return dataset


def _lines(a_obj, fig_id):
    return [line.get_ydata() for line in a_obj.axs_mpl[fig_id].lines]


def test_basic_analysis_v2_plots_i_and_q(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_basic_dataset(**{"0": _V2_S21})

    a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run()

    assert set(a_obj.figs_mpl) == {"Line plot x0-ch0-I", "Line plot x0-ch0-Q"}  # type: ignore
    (i_line,) = _lines(a_obj, "Line plot x0-ch0-I")
    (q_line,) = _lines(a_obj, "Line plot x0-ch0-Q")
    np.testing.assert_allclose(i_line, _V2_S21.real)
    np.testing.assert_allclose(q_line, _V2_S21.imag)
    # The repeated setpoint is plotted twice: the data is not put on a grid.
    x_values = a_obj.axs_mpl["Line plot x0-ch0-I"].lines[0].get_xdata()  # type: ignore
    np.testing.assert_array_equal(x_values, _V2_X)


def test_basic_analysis_v2_plots_magnitude_and_phase(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_basic_dataset(**{"0": _V2_S21})

    a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run(real_imag=False)

    assert set(a_obj.figs_mpl) == {  # type: ignore
        "Line plot x0-ch0-Magnitude",
        "Line plot x0-ch0-Phase",
    }
    (phase,) = _lines(a_obj, "Line plot x0-ch0-Phase")
    np.testing.assert_allclose(phase, np.angle(_V2_S21, deg=True))


def test_basic_analysis_v2_follows_real_imag_of_each_channel(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_basic_dataset(**{"0": _V2_S21, "1": _V2_S21, "2": _V2_S21})
    # Measurement control copies real_imag of the gettable to its channels.
    dataset["0"].attrs["real_imag"] = False
    dataset["1"].attrs["real_imag"] = True

    a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run()

    assert set(a_obj.figs_mpl) == {  # type: ignore
        "Line plot x0-ch0-Magnitude",
        "Line plot x0-ch0-Phase",
        "Line plot x0-ch1-I",
        "Line plot x0-ch1-Q",
        # A channel without the attribute is plotted as I and Q.
        "Line plot x0-ch2-I",
        "Line plot x0-ch2-Q",
    }


def test_basic_analysis_v2_real_imag_argument_overrides_the_channel(
    tmp_test_data_dir,
):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_basic_dataset(**{"0": _V2_S21})
    dataset["0"].attrs["real_imag"] = False

    a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run(real_imag=True)

    assert set(a_obj.figs_mpl) == {"Line plot x0-ch0-I", "Line plot x0-ch0-Q"}  # type: ignore


def test_basic_analysis_v2_plots_a_real_channel_once(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    states = np.array([0.0, 1.0, 1.0, 0.0])
    dataset = _v2_basic_dataset(**{"0": _V2_S21, "1": states})

    a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run()

    assert set(a_obj.figs_mpl) == {  # type: ignore
        "Line plot x0-ch0-I",
        "Line plot x0-ch0-Q",
        "Line plot x0-ch1",
    }
    (line,) = _lines(a_obj, "Line plot x0-ch1")
    np.testing.assert_array_equal(line, states)


def test_basic_analysis_v2_one_line_per_acquisition(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    two_per_point = np.stack([_V2_S21, 2 * _V2_S21], axis=1)
    dataset = _v2_basic_dataset(**{"0": two_per_point})

    a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run()

    lines = _lines(a_obj, "Line plot x0-ch0-I")
    assert len(lines) == 2
    np.testing.assert_allclose(lines[0], _V2_S21.real)
    np.testing.assert_allclose(lines[1], 2 * _V2_S21.real)


@pytest.mark.parametrize(
    "dims",
    [
        ["mc_point", "trace_index_1"],  # the samples of a trace
        ["mc_point", "acq_index_1", "repetition"],  # acquisitions and repetitions
    ],
)
def test_basic_analysis_v2_leaves_out_a_channel_with_other_dims_with_a_warning(
    tmp_test_data_dir, dims
):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_basic_dataset(**{"0": _V2_S21})
    shape = (len(_V2_X), *([2] * (len(dims) - 1)))
    dataset["1"] = (dims, np.ones(shape, dtype=complex), {"units": "V"})

    with pytest.warns(UserWarning, match="Channel '1' has the dimensions"):
        a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run()

    assert not any("ch1" in fig_id for fig_id in a_obj.figs_mpl)  # type: ignore
    assert "Line plot x0-ch0-I" in a_obj.figs_mpl  # type: ignore


def test_basic_analysis_v2_plots_against_every_settable(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_basic_dataset(n_settables=2, **{"0": _V2_S21})

    a_obj = ba.BasicAnalysis(dataset=dataset, dry_run=True).run()

    assert set(a_obj.figs_mpl) == {  # type: ignore
        "Line plot x0-ch0-I",
        "Line plot x0-ch0-Q",
        "Line plot x1-ch0-I",
        "Line plot x1-ch0-Q",
    }


def test_basic2d_analysis(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_2D_2PLOTS
    # here we see if figures are created
    ba.settings["mpl_fig_formats"] = [
        "svg",
    ]  # no png as this is very slow
    a_obj = ba.Basic2DAnalysis(tuid=tuid).run()
    ba.settings["mpl_fig_formats"] = []  # disabled again after running analysis

    assert set(a_obj.figs_mpl.keys()) == {  # type: ignore
        "Heatmap x0x1-y0",
        "Heatmap x0x1-y1",
        "Linecuts x0x1-y0",
        "Linecuts x0x1-y1",
    }

    exp_dir = dh.locate_experiment_container(a_obj.tuid, dh.get_datadir())  # type: ignore
    assert "analysis_Basic2DAnalysis" in os.listdir(exp_dir)
    analysis_dir = os.listdir(Path(exp_dir) / "analysis_Basic2DAnalysis")
    assert "figs_mpl" in analysis_dir


def test_basic2d_cyclic_cmap_detection(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_2D_CYCLIC
    # here we see if figures are created
    ba.settings["mpl_fig_formats"] = [
        "svg",
    ]  # no png as this is very slow
    a_obj = ba.Basic2DAnalysis(tuid=tuid).run()
    ba.settings["mpl_fig_formats"] = []  # disabled again after running analysis

    # no changes are made
    fig = a_obj.figs_mpl["Heatmap x0x1-y0"]  # type: ignore
    qm = fig.axes[0].collections[0]
    # assert colormap is default
    assert qm.get_cmap().name == "viridis"

    # range is auto set appropriately
    fig = a_obj.figs_mpl["Heatmap x0x1-y1"]  # type: ignore
    qm = fig.axes[0].collections[0]
    assert qm.get_clim() == (-180, 180)
    assert qm.get_cmap().name == "twilight_shifted"


def test_basic2d_adjust_cmap(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_2D_CYCLIC
    # here we see if figures are created
    ba.settings["mpl_fig_formats"] = [
        "svg",
    ]  # no png as this is very slow
    a_obj = ba.Basic2DAnalysis(tuid=tuid).run()
    ba.settings["mpl_fig_formats"] = []  # disabled again after running analysis

    # no changes are made
    fig = a_obj.figs_mpl["Heatmap x0x1-y0"]  # type: ignore
    qm = fig.axes[0].collections[0]
    # assert colormap is default
    assert qm.get_cmap().name == "viridis"

    # Change cmap
    a_obj.adjust_cmap("Accent")
    assert qm.get_cmap().name == "Accent"


_GRID_X0 = np.array([0.0, 1.0, 2.0])
_GRID_X1 = np.array([10.0, 20.0])
# One value per point; point (i, j) is x0 = _GRID_X0[i], x1 = _GRID_X1[j].
_GRID_S21 = np.array([[1 + 2j, 3 - 1j], [-2 + 0.5j, 0.5 + 0.5j], [1 - 1j, -1 + 2j]])


def _v2_grid_dataset(**channels):
    """A dataset v2 on the grid _GRID_X0 x _GRID_X1, with the given channels.

    Each channel holds values of shape (len(_GRID_X0), len(_GRID_X1), ...): one per
    point, and more dimensions after that if given.
    """
    settables = [ManualParameter("s0", unit="s"), ManualParameter("s1", unit="V")]
    x0, x1 = np.meshgrid(_GRID_X0, _GRID_X1, indexing="ij")
    dataset = dh.initialize_dataset_v2(
        settables, [x0.ravel(), x1.ravel()], experiment_attrs={"name": "v2 test"}
    )
    for name, values in channels.items():
        per_point = np.reshape(values, (x0.size, *np.shape(values)[2:]))
        dims = ["mc_point", f"acq_index_{name}", "trace"][: per_point.ndim]
        dataset[name] = (dims, per_point, {"long_name": name, "units": "V"})
    return dataset


def _heatmap(a_obj, fig_id):
    """The values of a heatmap, as (x1, x0)."""
    return np.asarray(a_obj.axs_mpl[fig_id].collections[0].get_array())


def test_basic2d_analysis_v2_plots_i_and_q(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_grid_dataset(**{"0": _GRID_S21})

    a_obj = ba.Basic2DAnalysis(dataset=dataset, dry_run=True).run()

    assert set(a_obj.figs_mpl) == {  # type: ignore
        "Heatmap x0x1-ch0-I",
        "Heatmap x0x1-ch0-Q",
        "Linecuts x0x1-ch0-I",
        "Linecuts x0x1-ch0-Q",
    }
    # x0 is on the x-axis and x1 on the y-axis.
    np.testing.assert_allclose(_heatmap(a_obj, "Heatmap x0x1-ch0-I"), _GRID_S21.real.T)
    np.testing.assert_allclose(_heatmap(a_obj, "Heatmap x0x1-ch0-Q"), _GRID_S21.imag.T)
    # One line per value of x1.
    lines = a_obj.axs_mpl["Linecuts x0x1-ch0-I"].lines  # type: ignore
    assert len(lines) == len(_GRID_X1)
    np.testing.assert_allclose(lines[1].get_xdata(), _GRID_X0)
    np.testing.assert_allclose(lines[1].get_ydata(), _GRID_S21[:, 1].real)


def test_basic2d_analysis_v2_plots_magnitude_and_phase(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_grid_dataset(**{"0": _GRID_S21})

    a_obj = ba.Basic2DAnalysis(dataset=dataset, dry_run=True).run(real_imag=False)

    assert "Heatmap x0x1-ch0-Magnitude" in a_obj.figs_mpl  # type: ignore
    np.testing.assert_allclose(
        _heatmap(a_obj, "Heatmap x0x1-ch0-Phase"), np.angle(_GRID_S21, deg=True).T
    )
    # The phase is in degrees, so it gets a circular colormap.
    quadmesh = a_obj.axs_mpl["Heatmap x0x1-ch0-Phase"].collections[0]  # type: ignore
    assert quadmesh.get_cmap().name.startswith("twilight")


def test_basic2d_analysis_v2_follows_real_imag_of_the_channel(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    dataset = _v2_grid_dataset(**{"0": _GRID_S21})
    dataset["0"].attrs["real_imag"] = False

    a_obj = ba.Basic2DAnalysis(dataset=dataset, dry_run=True).run()

    # The attribute is still there after the data is put on the grid.
    assert set(a_obj.figs_mpl) == {  # type: ignore
        "Heatmap x0x1-ch0-Magnitude",
        "Heatmap x0x1-ch0-Phase",
        "Linecuts x0x1-ch0-Magnitude",
        "Linecuts x0x1-ch0-Phase",
    }


def test_basic2d_analysis_v2_plots_a_real_channel_once(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    states = np.array([[0.0, 1.0], [1.0, 1.0], [0.0, 0.0]])
    dataset = _v2_grid_dataset(**{"1": states})

    a_obj = ba.Basic2DAnalysis(dataset=dataset, dry_run=True).run()

    assert set(a_obj.figs_mpl) == {"Heatmap x0x1-ch1", "Linecuts x0x1-ch1"}  # type: ignore
    np.testing.assert_array_equal(_heatmap(a_obj, "Heatmap x0x1-ch1"), states.T)


def test_basic2d_analysis_v2_plots_each_acquisition(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    two_per_point = np.stack([_GRID_S21, 2 * _GRID_S21], axis=-1)
    dataset = _v2_grid_dataset(**{"0": two_per_point})

    a_obj = ba.Basic2DAnalysis(dataset=dataset, dry_run=True).run()

    assert set(a_obj.figs_mpl) == {  # type: ignore
        f"{kind} x0x1-ch0-{part}-acq{k}"
        for kind in ("Heatmap", "Linecuts")
        for part in ("I", "Q")
        for k in (0, 1)
    }
    np.testing.assert_allclose(
        _heatmap(a_obj, "Heatmap x0x1-ch0-Q-acq1"), 2 * _GRID_S21.imag.T
    )


def test_basic2d_analysis_v2_leaves_out_a_trace_with_a_warning(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    trace = np.ones((3, 2, 1, 5), dtype=complex)  # 5 samples per point
    dataset = _v2_grid_dataset(**{"0": _GRID_S21, "1": trace})

    with pytest.warns(UserWarning, match="Channel '1' has the dimensions"):
        a_obj = ba.Basic2DAnalysis(dataset=dataset, dry_run=True).run()

    assert not any("ch1" in fig_id for fig_id in a_obj.figs_mpl)  # type: ignore
    assert "Heatmap x0x1-ch0-I" in a_obj.figs_mpl  # type: ignore


def test_display_figs(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    a_obj = ba.BasicAnalysis(tuid=TUID_1D_2PLOTS).run()
    a_obj.display_figs_mpl()  # should display figures in the output


def test_dataset_input_invalid():
    # a dataset with missing tuid is an invalid dataset

    # Create a custom dataset
    x0 = np.linspace(0, 2 * np.pi, 31)
    y0 = np.cos(x0)
    x0r = xr.DataArray(
        x0, name="x0", attrs={"name": "t", "long_name": "Time", "units": "s"}
    )
    y0r = xr.DataArray(
        y0, name="y0", attrs={"name": "A", "long_name": "Amplitude", "units": "V"}
    )

    dset = xr.Dataset({"x0": x0r, "y0": y0r}, attrs={"name": "custom cosine"})
    dset = dset.set_coords(["x0"])
    # no TUID attribute present

    with pytest.raises(AttributeError):
        ba.BasicAnalysis(dataset=dset).run()


def test_dataset_input(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    # Create a custom dataset
    x0 = np.linspace(0, 2 * np.pi, 31)
    y0 = np.cos(x0)
    x0r = xr.DataArray(
        x0, name="x0", attrs={"name": "t", "long_name": "Time", "units": "s"}
    )
    y0r = xr.DataArray(
        y0, name="y0", attrs={"name": "A", "long_name": "Amplitude", "units": "V"}
    )

    dset = xr.Dataset(
        {"x0": x0r, "y0": y0r},
        attrs={"name": "custom cosine", "tuid": "20210417-191934-749-41de74"},
    )
    dset = dset.set_coords(["x0"])

    # execute analysis with dataset as input argument
    a_obj = ba.BasicAnalysis(
        dataset=dset, settings_overwrite={"mpl_fig_formats": ["png"]}
    ).run()

    assert a_obj.dataset == dset

    exp_dir = dh.locate_experiment_container(a_obj.tuid, tmp_test_data_dir)  # type: ignore
    # assert a copy of the dataset was stored to disk.
    assert "dataset.hdf5" in os.listdir(exp_dir)
    # assert figures where stored to disk.
    assert "analysis_BasicAnalysis" in os.listdir(exp_dir)
    analysis_dir = os.listdir(Path(exp_dir) / "analysis_BasicAnalysis")
    assert "figs_mpl" in analysis_dir
    assert "Line plot x0-y0.png" in os.listdir(
        Path(exp_dir) / "analysis_BasicAnalysis" / "figs_mpl"
    )

    # test that the right figures get created.
    assert set(a_obj.figs_mpl.keys()) == {"Line plot x0-y0"}  # type: ignore


def test_basic_analysis_dry_run(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_1D_1PLOT
    exp_dir = Path(dh.locate_experiment_container(tuid, dh.get_datadir()))  # type: ignore

    # Other tests reuse this TUID and may have already run an analysis on it,
    # leaving an `analysis_BasicAnalysis` dir behind. Remove it (but keep the
    # raw dataset and other experiment files) so this test starts from a
    # known, analysis-free state regardless of test execution order. Without
    # this, a `dry_run=True` that fails to skip writing (e.g. only overwrites
    # existing files rather than creating new ones) could pass unnoticed.
    analysis_dir = exp_dir / "analysis_BasicAnalysis"
    if analysis_dir.exists():
        rmtree(analysis_dir)

    contents_before = set(exp_dir.rglob("*"))

    ba.settings["mpl_fig_formats"] = ["png", "svg"]
    try:
        ba.BasicAnalysis(tuid=tuid, dry_run=True).run()
    finally:
        ba.settings["mpl_fig_formats"] = []  # disabled again after running analysis

    # `dry_run=True` must not write anything (figures, quantities of interest,
    # processed dataset, fit results, ...) to the experiment container.
    assert set(exp_dir.rglob("*")) == contents_before


def test_basic_analysis_dry_run_custom_dataset(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    # Create a custom dataset with a TUID unused elsewhere, so that no
    # experiment container exists for it yet.
    x0 = np.linspace(0, 2 * np.pi, 31)
    y0 = np.cos(x0)
    x0r = xr.DataArray(
        x0, name="x0", attrs={"name": "t", "long_name": "Time", "units": "s"}
    )
    y0r = xr.DataArray(
        y0, name="y0", attrs={"name": "A", "long_name": "Amplitude", "units": "V"}
    )
    dset = xr.Dataset(
        {"x0": x0r, "y0": y0r},
        attrs={"name": "custom cosine", "tuid": "20210417-191934-749-41de75"},
    )
    dset = dset.set_coords(["x0"])

    a_obj = ba.BasicAnalysis(dataset=dset, dry_run=True).run()

    # With `dry_run=True`, not even a copy of the raw input dataset should be
    # written, so no experiment container should have been created at all.
    with pytest.raises(FileNotFoundError):
        dh.locate_experiment_container(a_obj.tuid, dh.get_datadir())  # type: ignore


def test_lmfit_par_to_ufloat():
    par = lmfit.Parameter("freq", value=4)
    par.stderr = 1

    ufloat_obj = ba.lmfit_par_to_ufloat(par)

    assert ufloat_obj.nominal_value == 4
    assert ufloat_obj.std_dev == 1

    # Make sure None does not raise errors
    par.stderr = None

    ufloat_obj = ba.lmfit_par_to_ufloat(par)

    assert ufloat_obj.nominal_value == 4
    assert np.isnan(ufloat_obj.std_dev)


def test_save_figures_mpl_does_not_block(tmp_test_data_dir):
    """
    With `save_figures_blocking=False`, `run()` (and thus `save_figures_mpl`)
    must not block the calling thread on the actual save to disk. A figure
    with a million points is slow enough to save that the save is still
    measurably in flight right after `run()` returns.
    """
    dh.set_datadir(tmp_test_data_dir)

    dset = xr.Dataset(
        {
            "x0": np.linspace(0, 1, 1_000_000),
            "y0": (("x0",), np.random.random(1_000_000)),
        },
        attrs={"name": "scatter", "tuid": "20220101-000000-000-abc123"},
    )
    a_obj = ba.Basic1DAnalysis(
        dataset=dset,
        settings_overwrite={
            "mpl_fig_formats": ["png"],
            "mpl_dpi": 300,
            "save_figures_blocking": False,
        },
    )

    a_obj.run()

    # If `run()` had blocked on the save, the future would already be done by
    # the time it returns (`save_figures_mpl` calls `future.result()` before
    # returning when blocking). It is not: `run()` handed control back while
    # the save is still in flight.
    assert len(a_obj._figure_save_futures) == 1  # type: ignore
    save_future = a_obj._figure_save_futures[0]  # type: ignore
    assert not save_future.done()
    saved_file = Path(a_obj.analysis_dir) / "figs_mpl" / "Line plot x0-y0.png"
    assert not saved_file.exists()

    # Wait for saving to finish and verify that the file now exists.
    a_obj.wait_for_figure_saves()
    assert save_future.done()
    assert saved_file.exists()

    # A million-point scatter plot at 300 dpi should be a substantial,
    # non-empty/non-corrupted file.
    assert saved_file.stat().st_size > 10_000


def test_save_fit_results_does_not_block(tmp_test_data_dir):
    """
    With `save_fit_results_blocking=False`, `run()` (and thus
    `save_fit_results`) must not block the calling thread on the actual save
    to disk. lmfit serializes a fit result to JSON, including its
    (potentially large) data/residual arrays, so a fit over 100 000 points is
    slow enough to save that the save is still measurably in flight right
    after `run()` returns.
    """
    dh.set_datadir(tmp_test_data_dir)

    dset = xr.Dataset(
        attrs={"name": "linear_fit", "tuid": "20220101-000000-001-abc124"}
    )
    a_obj = LinearFitAnalysis(
        dataset=dset,
        settings_overwrite={"save_fit_results_blocking": False},
    )

    a_obj.run()

    # If `run()` had blocked on the save, the future would already be done by
    # the time it returns (`save_fit_results` calls `future.result()` before
    # returning when blocking). It is not: `run()` handed control back while
    # the save is still in flight.
    assert len(a_obj._fit_result_save_futures) == 1  # type: ignore
    save_future = a_obj._fit_result_save_futures[0]  # type: ignore
    assert not save_future.done()
    # NB unlike matplotlib's savefig, lmfit opens (and thus creates) the file
    # before it starts writing to it, so its mere existence isn't proof the
    # write is still in progress -- `future.done()` above is the reliable
    # check.
    saved_file = Path(a_obj.results_dir) / "linear_fit.txt"

    # Wait for saving to finish and verify that the file now exists.
    a_obj.wait_for_fit_result_saves()
    assert save_future.done()
    assert saved_file.exists()

    # A fit result over 100 000 points serialized to JSON should be a
    # substantial, non-empty/non-corrupted file.
    assert saved_file.stat().st_size > 10_000


def test_background_save_future_self_cleans_up():
    """
    `_ALL_BACKGROUND_SAVE_FUTURES` is a module-level (process-lifetime) list,
    so if entries were only ever removed by `wait_for_all_background_saves`,
    a long-running process that saves many figures/fit results in the
    background without ever calling that function would leak one `Future`
    per save, forever. `_track_background_save_future` fixes this by having
    each future remove itself once it is done, so this list only ever holds
    futures for saves that are still in flight.
    """
    future = Future()

    ba._track_background_save_future(future)  # type: ignore

    # While the "save" hasn't completed, it must be tracked -- otherwise
    # `wait_for_all_background_saves` would not wait for it.
    assert future in ba._ALL_BACKGROUND_SAVE_FUTURES  # type: ignore

    future.set_result(None)

    # Once done, it must have removed itself: this is the leak fix. Without
    # it, this future -- and every other completed one -- would stay in the
    # list for the rest of the process' lifetime.
    assert future not in ba._ALL_BACKGROUND_SAVE_FUTURES  # type: ignore


def test_cached_snapshot_cached_property(monkeypatch):
    """Test that the snapshot extraction is cached."""
    mock_snapshot = MagicMock()
    monkeypatch.setattr(ba, "load_snapshot", mock_snapshot)

    tuid = TUID_1D_1PLOT
    a_obj = ba.BasicAnalysis(tuid=tuid)

    _ = a_obj.cached_snapshot
    assert mock_snapshot.called

    # Call second time. Should still be called only once
    _ = a_obj.cached_snapshot
    assert mock_snapshot.call_count == 1


def test_extract_parameter_value_from_snapshot(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_DUMMY_INSTRUMENT_SNAPSHOT
    a_obj = ba.BasicAnalysis(tuid=tuid)

    parameter_name = "DummyInstrument.settable_param"
    value = a_obj.extract_parameter_value_from_snapshot(parameter_name)
    assert isinstance(value, float)
    assert value == 5.0


def test_extract_parameter_value_from_snapshot_default(tmp_test_data_dir, caplog):
    dh.set_datadir(tmp_test_data_dir)

    tuid = TUID_DUMMY_INSTRUMENT_SNAPSHOT
    a_obj = ba.BasicAnalysis(tuid=tuid)

    parameter_name = "nonexisting.parameter"
    with pytest.raises(KeyError):
        value = a_obj.extract_parameter_value_from_snapshot(parameter_name)

    value = a_obj.extract_parameter_value_from_snapshot(parameter_name, default=1.0)
    assert value == 1.0
    assert (
        f"Could not extract parameter '{parameter_name}' from snapshot" in caplog.text
    )


def test_extract_parameter_value_from_snapshot_missing_snapshot(
    tmp_test_data_dir, caplog
):
    dh.set_datadir(tmp_test_data_dir)

    # This dataset has no snapshot.json
    tuid = TUID_1D_1PLOT
    a_obj = ba.BasicAnalysis(tuid=tuid)

    parameter_name = "DummyInstrument.settable_param"
    with pytest.raises(FileNotFoundError):
        a_obj.extract_parameter_value_from_snapshot(parameter_name)

    value = a_obj.extract_parameter_value_from_snapshot(parameter_name, default=1.0)
    assert value == 1.0
    assert f"Could not find snapshot for TUID {tuid}" in caplog.text
