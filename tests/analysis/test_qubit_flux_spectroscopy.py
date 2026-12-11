# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name  # in order to keep the fixture in the same file
# pylint: disable=invalid-name
from pathlib import Path
import warnings

import pytest

from quantify.analysis.spectroscopy_analysis import QubitFluxSpectroscopyAnalysis
import quantify.data.handling as dh
from tests.fixtures.data import *  # noqa: F403


@pytest.fixture(
    scope="session",
    params=[
        (
            "20230309-235354-353-9c94c5",
            -0.049842003104,  # 'sweetspot'
            6355322856.14,  # 'sweetspot_freq'
        ),
        (
            "20230523-110858-666-7a7dbb",
            -0.033165989078738814,
            5646531633.665411,
        ),
    ],
)
def analysis_and_ref(tmp_test_data_dir, request):
    dh.set_datadir(tmp_test_data_dir)

    tuid, offset_0, frequency_0 = request.param
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.filterwarnings(
            "ignore", category=FutureWarning, module="uncertainties"
        )
        analysis = QubitFluxSpectroscopyAnalysis(
            tuid=tuid, dataset=dh.load_dataset(tuid)
        ).run()

    return analysis, (offset_0, frequency_0)


def test_load_fit_results(analysis_and_ref, tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    analysis, _ = analysis_and_ref
    for fit_name, fit_result in analysis.fit_results.items():
        loaded_fit_result = QubitFluxSpectroscopyAnalysis.load_fit_result(
            tuid=analysis.tuid, fit_name=fit_name
        )
        assert loaded_fit_result.params == fit_result.params


def test_processed_dataset(analysis_and_ref, tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    analysis, _ = analysis_and_ref

    container = Path(dh.locate_experiment_container(analysis.tuid))
    file_path = (
        container / "analysis_QubitFluxSpectroscopyAnalysis" / "dataset_processed.hdf5"
    )
    _ = dh.load_dataset_from_path(file_path)


# pylint: disable=invalid-name
def test_quantities_of_interest(analysis_and_ref):
    analysis, (offset_0, frequency_0) = analysis_and_ref
    assert set(analysis.quantities_of_interest.keys()) == {
        "fit_msg",
        "fit_result",
        "fit_success",
        "sweetspot_freq",
        "sweetspot",
        "a",
        "b",
        "c",
    }
    fitted_freq = analysis.quantities_of_interest["sweetspot_freq"]
    fitted_offs = analysis.quantities_of_interest["sweetspot"]

    # Tests that the fitted values are approximately correct.
    assert abs(frequency_0 - fitted_freq) < 5 * fitted_freq.std_dev
    assert abs(offset_0 - fitted_offs.nominal_value) < 5 * fitted_offs.std_dev


@pytest.mark.parametrize(
    "tuid, offset_0, frequency_0",
    [
        ("20230309-235354-353-9c94c5", -0.049842003104, 6355322856.14),
        ("20230523-110858-666-7a7dbb", -0.033165989078738814, 5646531633.665411),
    ],
)
def test_qubit_flux_spectroscopy_analysis_on_dataset_v2(
    tmp_test_data_v2_dir, tuid, offset_0, frequency_0
):
    analysis = QubitFluxSpectroscopyAnalysis(tuid=tuid).run()

    assert dh.is_dataset_v2(analysis.dataset)
    assert set(analysis.figs_mpl) == {"qfs"}
    assert analysis.dataset_processed.Magnitude.dims == ("Frequency", "Offset")
    qoi = analysis.quantities_of_interest
    assert qoi["fit_success"] is True
    # The fitted values are correct to within 5 standard deviations.
    assert abs(frequency_0 - qoi["sweetspot_freq"]) < 5 * qoi["sweetspot_freq"].std_dev
    assert abs(offset_0 - qoi["sweetspot"].nominal_value) < 5 * qoi["sweetspot"].std_dev
