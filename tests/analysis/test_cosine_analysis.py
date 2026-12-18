# pylint: disable=missing-function-docstring
"""Tests of the cosine analysis on a legacy dataset and on a dataset v2."""

import numpy as np
import pytest
from pytest import approx
from qcodes import ManualParameter

from quantify.analysis.cosine_analysis import CosineAnalysis
import quantify.data.handling as dh

COSINE_TUID = "20200430-170837-001-315f36"


@pytest.fixture(autouse=True)
def raise_on_analysis_error(monkeypatch):
    # run() only logs the error of a step, and a figure is stored before its data is
    # read, so without this an error in a step would go unnoticed.
    monkeypatch.setenv("RAISE_ON_ANALYSIS_ERROR", "1")


def _assert_cosine_of_the_test_data(analysis):
    # The test data is a cosine with frequency 0.5 and amplitude 1, without noise.
    assert set(analysis.figs_mpl) == {"cos_fit"}
    qoi = analysis.quantities_of_interest
    assert qoi["fit_success"]
    assert qoi["frequency"].nominal_value == approx(0.5, abs=1e-6)
    assert qoi["amplitude"].nominal_value == approx(1.0, abs=1e-6)
    # The unit of the data, in the text box and on the axis.
    assert "mV" in qoi["fit_msg"]
    assert analysis.axs_mpl["cos_fit"].get_ylabel() == "Signal level [V]"


def test_cosine_analysis_on_a_legacy_dataset(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)

    analysis = CosineAnalysis(tuid=COSINE_TUID).run()

    assert not dh.is_dataset_v2(analysis.dataset)
    _assert_cosine_of_the_test_data(analysis)


def test_cosine_analysis_on_a_dataset_v2(tmp_test_data_v2_dir):
    analysis = CosineAnalysis(tuid=COSINE_TUID).run()

    assert dh.is_dataset_v2(analysis.dataset)
    _assert_cosine_of_the_test_data(analysis)


@pytest.mark.parametrize(
    "real_imag, amplitude",
    [
        # The real part is the cosine times cos(phase), the magnitude is the cosine.
        (True, 0.5 * np.cos(0.3)),
        (False, 0.5),
    ],
)
def test_cosine_analysis_fits_the_real_part_or_the_magnitude(
    tmp_test_data_dir, real_imag, amplitude
):
    dh.set_datadir(tmp_test_data_dir)
    x_values = np.linspace(0, 2, 50)
    magnitude = 1.5 + 0.5 * np.cos(2 * np.pi * x_values)
    dataset = dh.initialize_dataset_v2(
        [ManualParameter("x", unit="s")],
        [x_values],
        experiment_attrs={"name": "complex cosine"},
    )
    dataset["0"] = (
        ("mc_point",),
        magnitude * np.exp(0.3j),
        {"units": "A", "real_imag": real_imag},
    )

    analysis = CosineAnalysis(tuid=dataset.tuid, dataset=dataset).run()

    qoi = analysis.quantities_of_interest
    assert qoi["fit_success"]
    assert qoi["frequency"].nominal_value == approx(1.0, abs=1e-6)
    assert qoi["amplitude"].nominal_value == approx(amplitude, abs=1e-6)
    # The unit comes from the channel.
    assert "mA" in qoi["fit_msg"]
