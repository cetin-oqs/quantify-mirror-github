# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name  # in order to keep the fixture in the same file
# pylint: disable=invalid-name

import numpy as np
import pytest
import xarray as xr

from quantify.analysis.time_of_flight_analysis import TimeOfFlightAnalysis
import quantify.data.handling as dh
from tests.fixtures.data import *  # noqa: F403


@pytest.fixture(
    scope="session",
    params=[
        (
            "20230927-143533-006-fe2167",
            149e-9,  # time of flight
            4.0e-9,  # acquisition delay
        ),
        (
            "20230927-143533-006-fe2167",
            265e-9,  # time of flight
            120e-9,  # acquisition delay
        ),
        (
            "20230927-143514-589-e1a20e-time_of_light_calibration_fit_fail",
            None,  # time of flight
            4.0e-9,  # acquisition delay
        ),
    ],
)
def analysis_and_ref(tmp_test_data_dir, request):
    dh.set_datadir(tmp_test_data_dir)

    tuid, tof, acq_delay = request.param

    analysis = TimeOfFlightAnalysis(tuid=tuid, dataset=dh.load_dataset(tuid)).run(
        acquisition_delay=acq_delay
    )

    return analysis, (tof, acq_delay)


def test_load_fit_results(analysis_and_ref, tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    analysis, _ = analysis_and_ref
    for fit_name, fit_result in analysis.fit_results.items():
        loaded_fit_result = TimeOfFlightAnalysis.load_fit_result(
            tuid=analysis.tuid, fit_name=fit_name
        )
        assert loaded_fit_result.params == fit_result.params


# pylint: disable=invalid-name
def test_quantities_of_interest(analysis_and_ref):
    analysis, (tof, acq_delay) = analysis_and_ref
    acq_delay_ns = round(acq_delay * 1e9)

    assert {"fit_success", "fit_msg"} <= set(analysis.quantities_of_interest.keys())
    assert len(set(analysis.quantities_of_interest.keys())) <= 4

    if "tof" in set(analysis.quantities_of_interest.keys()):
        assert {"nco_prop_delay", "tof"} < set(analysis.quantities_of_interest.keys())
        assert analysis.quantities_of_interest["fit_success"]
        assert abs(tof - analysis.quantities_of_interest["tof"]) < 1e-9
    else:
        assert not analysis.quantities_of_interest["fit_success"]
        assert (
            analysis.quantities_of_interest["fit_msg"]
            == "Can not find the Time of flight,\n"
            + f"try to reduce the acquisition_delay (current value: {acq_delay_ns} ns)."
        )


# Dataset v2: the same measurements, saved with one channel per acquisition.

FIT_FAIL_TUID = "20230927-143514-589-e1a20e-time_of_light_calibration_fit_fail"


@pytest.mark.parametrize(
    "tuid, tof, acquisition_delay",
    [
        ("20230927-143533-006-fe2167", 149e-9, 4.0e-9),
        ("20230927-143533-006-fe2167", 265e-9, 120e-9),
        (FIT_FAIL_TUID, None, 4.0e-9),
    ],
)
def test_time_of_flight_analysis_on_dataset_v2(
    tmp_test_data_v2_dir, tuid, tof, acquisition_delay
):
    analysis = TimeOfFlightAnalysis(tuid=tuid).run(acquisition_delay=acquisition_delay)

    assert dh.is_dataset_v2(analysis.dataset)
    assert set(analysis.figs_mpl) == {"Time_of_flight"}
    assert analysis.dataset_processed.Magnitude.dims == ("Time",)
    qoi = analysis.quantities_of_interest
    if tof is None:
        assert not qoi["fit_success"]
        assert "Can not find the Time of flight" in qoi["fit_msg"]
    else:
        assert qoi["fit_success"]
        # The time of flight is a whole number of ns, so 1 ns must be detected.
        assert qoi["tof"] == pytest.approx(tof, abs=1e-12)


def test_dataset_v2_gives_the_same_trace_as_the_legacy_dataset(
    tmp_test_data_dir, tmp_test_data_v2_dir
):
    tuid = "20230927-143533-006-fe2167"
    dh.set_datadir(tmp_test_data_dir)
    legacy = TimeOfFlightAnalysis(tuid=tuid).run()
    dh.set_datadir(tmp_test_data_v2_dir)
    v2 = TimeOfFlightAnalysis(tuid=tuid).run()

    # The legacy trace is the magnitude y0. The v2 trace is |S21|, which is the same
    # to within the rounding of the conversion.
    np.testing.assert_allclose(
        v2.dataset_processed.Magnitude.values,
        legacy.dataset_processed.Magnitude.values,
        rtol=1e-12,
    )
    assert v2.dataset_processed.Magnitude.units == "V"
    np.testing.assert_array_equal(
        v2.dataset_processed.Time.values, legacy.dataset_processed.Time.values
    )


def test_legacy_dataset_uses_y0_as_the_trace(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = "20230927-143533-006-fe2167"
    dataset = dh.load_dataset(tuid)
    expected = TimeOfFlightAnalysis(tuid=tuid, dataset=dataset).run()
    # y1 holds the phase in deg in this dataset. When y1 is not a phase, it is not
    # part of the trace either.
    dataset["y1"] = (dataset.y1.dims, np.full(dataset.y1.shape, 3.0), {"units": "V"})

    analysis = TimeOfFlightAnalysis(tuid=tuid, dataset=dataset).run()

    np.testing.assert_array_equal(
        analysis.dataset_processed.Magnitude.values, dataset.y0.values
    )
    assert (
        analysis.quantities_of_interest["tof"] == expected.quantities_of_interest["tof"]
    )


def _trace_dataset_v2(values, dims, channels=("0",)):
    """A dataset v2 whose channels hold ``values``, with the given dimensions."""
    attrs = {"acq_protocol": "Trace", "units": "V", "real_imag": True}
    data_vars = {
        name: xr.DataArray(values, dims=dims, attrs=attrs) for name in channels
    }
    dataset_attrs = {
        "dataset_v2": True,
        "tuid": dh.gen_tuid(),
        "name": "time of flight",
    }
    return xr.Dataset(data_vars, attrs=dataset_attrs)


def _step_trace(step_sample=200):
    """The trace of a pulse that starts at ``step_sample``, with a phase."""
    # The phase must not matter, only the magnitude.
    return np.where(np.arange(500) < step_sample, 0.01, 1.0) * np.exp(0.7j)


def _process(dataset):
    # run() only logs the error of a step, so the step is called directly.
    analysis = TimeOfFlightAnalysis(tuid=dataset.tuid, dataset=dataset)
    analysis.acquisition_delay_ns = 4
    analysis.playback_delay_ns = 146
    analysis.process_data()
    return analysis


def test_time_of_flight_analysis_on_the_trace_of_one_point(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    trace = _step_trace()
    dataset = _trace_dataset_v2(trace.reshape(1, 500), ("mc_point", "trace_index_0"))

    analysis = TimeOfFlightAnalysis(tuid=dataset.tuid, dataset=dataset).run(
        acquisition_delay=4e-9
    )

    qoi = analysis.quantities_of_interest
    assert qoi["fit_success"]
    assert qoi["tof"] == pytest.approx(204e-9, abs=1e-12)
    assert qoi["nco_prop_delay"] == pytest.approx(204e-9 - 146e-9, abs=1e-12)
    magnitude = analysis.dataset_processed.Magnitude
    assert magnitude.dims == ("Time",)
    assert magnitude.size == 500
    assert magnitude.attrs["units"] == "V"
    np.testing.assert_allclose(magnitude.data, np.abs(trace))
    np.testing.assert_array_equal(
        analysis.dataset_processed.Time.data, np.arange(500) + 4
    )


@pytest.mark.parametrize(
    "dims, shape",
    [
        (("mc_point",), (500,)),
        (("mc_point", "trace_index_0"), (1, 500)),
        (("trace_index_0", "mc_point"), (500, 1)),
        (("mc_point", "trace_index_0"), (500, 1)),
        (("mc_point", "acq_index_0", "trace_index_0"), (1, 1, 500)),
    ],
)
def test_time_of_flight_analysis_accepts_one_trace_in_any_dimension_order(dims, shape):
    # Dimensions of length one are left out, so neither their order nor which of the
    # dimensions holds the samples matters.
    trace = _step_trace()
    dataset = _trace_dataset_v2(trace.reshape(shape), dims)

    analysis = _process(dataset)

    np.testing.assert_allclose(analysis.dataset_processed.Magnitude.data, np.abs(trace))


@pytest.mark.parametrize(
    "dims, shape",
    [
        (("mc_point", "trace_index_0"), (2, 500)),
        # Two different acquisitions must not be glued into one trace.
        (("mc_point", "acq_index_0", "trace_index_0"), (1, 2, 250)),
    ],
)
def test_time_of_flight_analysis_refuses_more_than_one_trace(dims, shape):
    dataset = _trace_dataset_v2(np.zeros(shape, dtype=complex), dims)

    with pytest.raises(ValueError, match="needs one trace"):
        _process(dataset)


def test_time_of_flight_analysis_refuses_more_than_one_channel():
    dataset = _trace_dataset_v2(_step_trace(), ("mc_point",), channels=("0", "1"))

    with pytest.raises(ValueError, match="channels"):
        _process(dataset)
