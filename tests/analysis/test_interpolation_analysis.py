# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name  # in order to keep the fixture in the same file

from collections.abc import Iterable

import numpy as np
import pytest
from qcodes import ManualParameter

from quantify.analysis import interpolation_analysis as ia
import quantify.data.handling as dh
from quantify.data.types import TUID
from quantify.visualization.plot_interpolation import interpolate_heatmap
from tests.fixtures.data import *  # noqa: F403

tuid_list = [TUID("20210419-170747-902-9c5a05")]
offset_list = [[0.0008868002631485698, 0.006586920009126688]]


@pytest.fixture(scope="session", autouse=True)
def analysis(tmp_test_data_dir: str) -> list:
    """
    Used to run the analysis a single time and run unit tests against the created
    analysis object.
    """
    dh.set_datadir(tmp_test_data_dir)
    analysis = [ia.InterpolationAnalysis2D(tuid=tuid).run() for tuid in tuid_list]

    return analysis


def test_figures_generated(analysis: Iterable) -> None:
    """
    Test that the right figures get created.
    """
    for a_obj in analysis:
        assert set(a_obj.figs_mpl.keys()) == {
            "Signalhound Power interpolating",
        }


# Dataset v2.


@pytest.fixture(autouse=True)
def raise_on_analysis_error(monkeypatch):
    # run() only logs the error of a step and returns. With this variable it raises,
    # so an error in a step fails the test.
    monkeypatch.setenv("RAISE_ON_ANALYSIS_ERROR", "1")


def _image(analysis, fig_id):
    """The interpolated data, the extent and the labels of a figure."""
    fig = analysis.figs_mpl[fig_id]
    ax = analysis.axs_mpl[fig_id]
    image = ax.images[0]
    return (
        np.ma.filled(image.get_array(), np.nan),
        image.get_extent(),
        (ax.get_xlabel(), ax.get_ylabel(), fig.axes[1].get_ylabel()),
    )


def test_interpolation_of_a_dataset_v2_equals_the_interpolation_of_the_legacy_dataset(
    analysis, tmp_test_data_v2_dir
):
    legacy = analysis[0]

    result = ia.InterpolationAnalysis2D(tuid=tuid_list[0]).run()

    assert dh.is_dataset_v2(result.dataset)
    assert set(result.figs_mpl) == set(legacy.figs_mpl)
    fig_id = "Signalhound Power interpolating"
    data, extent, labels = _image(result, fig_id)
    legacy_data, legacy_extent, legacy_labels = _image(legacy, fig_id)
    np.testing.assert_allclose(data, legacy_data, rtol=1e-9)
    assert extent == legacy_extent
    assert labels == legacy_labels


@pytest.mark.parametrize("real_imag", [True, False])
def test_interpolation_of_a_complex_channel_gives_a_figure_for_each_real_variable(
    tmp_test_data_dir, real_imag
):
    dh.set_datadir(tmp_test_data_dir)
    x0 = np.tile(np.linspace(0, 1, 5), 4)
    x1 = np.repeat(np.linspace(0, 2, 4), 5)
    channel = (1 + x0) * np.exp(1j * x1)
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("a", unit="s"), ManualParameter("b", unit="V")],
        [x0, x1],
        experiment_attrs={"name": "complex interpolation"},
    )
    dataset["0"] = (("mc_point",), channel, {"units": "A", "real_imag": real_imag})
    if real_imag:
        parts = {"I": (channel.real, "A"), "Q": (channel.imag, "A")}
    else:
        parts = {
            "Magnitude": (np.abs(channel), "A"),
            "Phase": (np.angle(channel, deg=True), "deg"),
        }

    analysis = ia.InterpolationAnalysis2D(tuid=dataset.tuid, dataset=dataset).run()

    assert set(analysis.figs_mpl) == {
        f"Channel 0 {part} interpolating" for part in parts
    }
    for part, (values, unit) in parts.items():
        data, extent, labels = _image(analysis, f"Channel 0 {part} interpolating")
        np.testing.assert_allclose(
            data, interpolate_heatmap(x0, x1, values)[2], rtol=1e-9
        )
        np.testing.assert_allclose(extent, (0, 1, 0, 2))
        assert labels == ("a [s]", "b [V]", f"Channel 0 {part} [{unit}]")


def test_interpolation_of_a_complex_and_a_real_channel_gives_three_figures(
    tmp_test_data_dir,
):
    dh.set_datadir(tmp_test_data_dir)
    x0 = np.tile(np.linspace(0, 1, 5), 4)
    x1 = np.repeat(np.linspace(0, 2, 4), 5)
    complex_channel = (1 + x0) * np.exp(1j * x1)
    real_channel = x0 * x1
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("a", unit="s"), ManualParameter("b", unit="V")],
        [x0, x1],
        experiment_attrs={"name": "two channels"},
    )
    dataset["0"] = (("mc_point",), complex_channel, {"units": "A", "real_imag": True})
    dataset["1"] = (("mc_point",), real_channel, {"units": "W"})

    analysis = ia.InterpolationAnalysis2D(tuid=dataset.tuid, dataset=dataset).run()

    expected = {
        "Channel 0 I": (complex_channel.real, "A"),
        "Channel 0 Q": (complex_channel.imag, "A"),
        "Channel 1": (real_channel, "W"),
    }
    assert set(analysis.figs_mpl) == {f"{name} interpolating" for name in expected}
    for name, (values, unit) in expected.items():
        data, _, labels = _image(analysis, f"{name} interpolating")
        np.testing.assert_allclose(
            data, interpolate_heatmap(x0, x1, values)[2], rtol=1e-9
        )
        assert labels[2] == f"{name} [{unit}]"
