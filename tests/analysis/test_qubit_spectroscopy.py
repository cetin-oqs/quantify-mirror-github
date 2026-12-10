# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name  # in order to keep the fixture in the same file
# pylint: disable=invalid-name
from pathlib import Path
import warnings

import pytest
from pytest import approx

from quantify.analysis.spectroscopy_analysis import QubitSpectroscopyAnalysis
import quantify.data.handling as dh
from tests.fixtures.data import *  # noqa: F403


@pytest.fixture(
    scope="session",
    params=[
        ("20230523-175716-868-8746ad", 5635062937.11554),
        ("20230523-114322-399-dacb68", 4544928307.951747),
        ("20230508-122129-027-38881c", 6230583873.24426),
    ],
)
def analysis_and_ref(tmp_test_data_dir, request):
    dh.set_datadir(tmp_test_data_dir)

    tuid, frequency_0 = request.param
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.filterwarnings(
            "ignore", category=FutureWarning, module="uncertainties"
        )
        analysis = QubitSpectroscopyAnalysis(
            tuid=tuid, dataset=dh.load_dataset(tuid)
        ).run()

    return analysis, (frequency_0,)


def test_load_fit_results(analysis_and_ref, tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    analysis, _ = analysis_and_ref
    for fit_name, fit_result in analysis.fit_results.items():
        loaded_fit_result = QubitSpectroscopyAnalysis.load_fit_result(
            tuid=analysis.tuid, fit_name=fit_name
        )
        assert loaded_fit_result.params == fit_result.params


def test_processed_dataset(analysis_and_ref, tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    analysis, _ = analysis_and_ref

    container = Path(dh.locate_experiment_container(analysis.tuid))
    file_path = (
        container / "analysis_QubitSpectroscopyAnalysis" / "dataset_processed.hdf5"
    )
    dataset_processed = dh.load_dataset_from_path(file_path)

    assert hasattr(dataset_processed, "Magnitude")


# pylint: disable=invalid-name
def test_quantities_of_interest(analysis_and_ref):
    analysis, (frequency_0,) = analysis_and_ref

    fitted_freq = analysis.quantities_of_interest["frequency_01"]

    # Tests that the fitted values are approximately correct.
    assert abs(frequency_0 - fitted_freq) < 5 * fitted_freq.std_dev


@pytest.mark.parametrize(
    "tuid, frequency_0",
    [
        ("20230523-175716-868-8746ad", 5.63506e9),
        ("20230523-114322-399-dacb68", 4.54493e9),
        ("20230508-122129-027-38881c", 6.230584e9),
    ],
)
def test_qubit_spectroscopy_analysis_on_dataset_v2(
    tmp_test_data_v2_dir, tuid, frequency_0
):
    analysis = QubitSpectroscopyAnalysis(tuid=tuid).run()

    assert dh.is_dataset_v2(analysis.dataset)
    assert set(analysis.figs_mpl) == {"QubitSpectroscopyAnalysis"}
    assert analysis.dataset_processed.Magnitude.dims == ("x0",)
    qoi = analysis.quantities_of_interest
    assert qoi["fit_success"] is True
    # The fitted frequency is correct to within 5 standard deviations.
    fitted_freq = qoi["frequency_01"]
    assert frequency_0 == approx(fitted_freq.nominal_value, abs=5 * fitted_freq.std_dev)
