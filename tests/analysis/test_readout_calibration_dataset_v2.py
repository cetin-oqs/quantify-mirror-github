# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name  # in order to keep the fixture in the same file
"""
Tests of the readout calibration analysis on a dataset v2.

The dataset v2 of each tuid holds the same measurement as the legacy dataset of the same
tuid, so the reference values are those of ``test_readout_calibration.py``.
"""

from pathlib import Path

import numpy as np
import pytest
from qcodes.parameters import ManualParameter
import xarray as xr

from quantify.analysis.readout_calibration_analysis import (
    ReadoutCalibrationAnalysis,
)
import quantify.data.handling as dh

REFERENCES = [
    # tuid, threshold, angle
    ("20230509-135911-755-9471f2", 0.0090165, -0.020234 + np.pi),
    ("20230509-135927-693-0977e0", 0.0081609, -0.13452 + np.pi),
    ("20230509-152441-841-faef49", 0.0079211, -0.11857 + np.pi),
    ("20250522-124805-670-268fee", -0.0006539222727661782, 7.412065607082965),
    ("20250522-124811-167-62ba0c", 0.0006895225374590243, 4.057147283249042),
    ("20250522-125147-088-126753", -0.000683036945318069, 6.288826679632406),
    ("20250522-125152-962-78e4bc", 0.0006960853616184543, 3.1061587727080457),
]


@pytest.fixture(params=REFERENCES, ids=[reference[0] for reference in REFERENCES])
def analysis_and_ref(tmp_test_data_v2_dir, request):
    tuid, threshold, angle = request.param
    analysis = ReadoutCalibrationAnalysis(tuid=tuid).run()

    return analysis, (threshold, angle)


# pylint: disable=invalid-name
def test_quantities_of_interest_on_dataset_v2(analysis_and_ref):
    analysis, (threshold, angle) = analysis_and_ref

    assert dh.is_dataset_v2(analysis.dataset)
    assert set(analysis.figs_mpl) == {"rca"}
    qoi = analysis.quantities_of_interest
    assert qoi["fit_success"]
    # .1 mV allowance
    assert abs(threshold - qoi["acq_threshold"].nominal_value) < 1e-4
    # 1e-4 radian allowance
    assert abs(angle - qoi["acq_rotation_rad"].nominal_value) < 1e-4


def test_processed_dataset_on_dataset_v2(analysis_and_ref):
    analysis, _ = analysis_and_ref
    channel = analysis.dataset["0"]
    processed = analysis.dataset_processed

    assert set(processed.data_vars) == {"y0", "y1"}
    assert processed.y0.dims == processed.y1.dims == ("x0",)
    np.testing.assert_array_equal(processed.x0.values, analysis.dataset.x0.values)
    np.testing.assert_array_equal(processed.y0.values, channel.values.real)
    np.testing.assert_array_equal(processed.y1.values, channel.values.imag)
    assert processed.y0.units == processed.y1.units == channel.units
    assert not dh.is_dataset_v2(processed)

    container = Path(dh.locate_experiment_container(analysis.tuid))
    file_path = (
        container / "analysis_ReadoutCalibrationAnalysis" / "dataset_processed.hdf5"
    )
    loaded = dh.load_dataset_from_path(file_path)
    np.testing.assert_array_equal(loaded.y0.values, processed.y0.values)


def test_print_error_without_crash_on_dataset_v2(tmp_test_data_v2_dir, capsys):
    tuid = REFERENCES[0][0]
    bad_ds = dh.load_dataset(tuid)
    bad_ds["0"].data = np.full(bad_ds["0"].shape, complex("nan"))

    _ = ReadoutCalibrationAnalysis(dataset=bad_ds).run()

    captured = capsys.readouterr()
    assert "Error during fit:" in captured.out


def test_processed_dataset_is_the_same_as_that_of_the_legacy_dataset(
    analysis_and_ref, tmp_test_data_dir
):
    analysis, _ = analysis_and_ref
    dh.set_datadir(tmp_test_data_dir)
    legacy = ReadoutCalibrationAnalysis(
        tuid=analysis.tuid, dataset=dh.load_dataset(analysis.tuid)
    )
    legacy.process_data()

    for name in ("x0", "y0", "y1"):
        np.testing.assert_array_equal(
            analysis.dataset_processed[name].values,
            legacy.dataset_processed[name].values,
        )


def test_dataset_v2_without_the_marker_attribute(tmp_test_data_v2_dir):
    # A dataset v2 made before the attribute existed is recognised by mc_point alone.
    dataset = dh.load_dataset(REFERENCES[0][0])
    del dataset.attrs[dh.DATASET_V2_ATTR]
    assert dh.is_dataset_v2(dataset)

    analysis = ReadoutCalibrationAnalysis(dataset=dataset).run()

    assert analysis.quantities_of_interest["fit_success"]


def _process(dataset):
    # run() only logs the error of a step, so the step is called directly.
    ReadoutCalibrationAnalysis(dataset=dataset).process_data()


def test_refuses_more_than_one_channel(tmp_test_data_v2_dir):
    dataset = dh.load_dataset(REFERENCES[0][0])
    dataset["1"] = dataset["0"]

    with pytest.raises(ValueError, match="exactly one channel"):
        _process(dataset)


def test_refuses_a_channel_that_is_not_complex(tmp_test_data_v2_dir):
    dataset = dh.load_dataset(REFERENCES[0][0])
    dataset["0"] = dataset["0"].real

    with pytest.raises(ValueError, match="one complex value per point"):
        _process(dataset)


def test_refuses_a_channel_with_more_than_one_value_per_point(tmp_test_data_v2_dir):
    dataset = dh.load_dataset(REFERENCES[0][0])
    values = np.stack([dataset["0"].values] * 3, axis=1)
    dataset = dataset.drop_vars("0")
    dataset["0"] = (("mc_point", "acq_index_0"), values, {"units": "V"})

    with pytest.raises(ValueError, match="one complex value per point"):
        _process(dataset)


def test_refuses_a_second_settable():
    settables = [ManualParameter("state", unit=""), ManualParameter("amp", unit="V")]
    dataset = dh.initialize_dataset_v2(
        settables,
        [np.array([0.0, 0.0, 1.0, 1.0]), np.array([0.0, 1.0, 0.0, 1.0])],
    )
    dataset["0"] = xr.DataArray(
        np.arange(4) * (1 + 1j), dims="mc_point", attrs={"units": "V"}
    )

    with pytest.raises(ValueError, match="one complex value per point"):
        _process(dataset)
