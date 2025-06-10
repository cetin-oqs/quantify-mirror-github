# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name  # in order to keep the fixture in the same file

import numpy as np
import pytest

from quantify.analysis.calibration import (
    has_calibration_points,
    rotate_to_calibrated_axis,
)
from quantify.analysis.single_qubit_timedomain import SingleQubitTimedomainAnalysis
from quantify.data.handling import set_datadir
from tests.fixtures.data import *  # noqa: F403


@pytest.fixture(scope="module", name="angles")
def fixture_angles():
    return np.arange(0, 2 * np.pi, 2 * np.pi / 17)


def test_rotate_to_calibrated_axis():
    ref_val_0 = 0.24 + 324 * 1j
    ref_val_1 = 0.89 + 0.324 * 1j
    data = np.array([ref_val_0, ref_val_1])

    corrected_data = np.real(
        rotate_to_calibrated_axis(data, ref_val_0=ref_val_0, ref_val_1=ref_val_1)
    )

    np.testing.assert_array_almost_equal(
        actual=corrected_data, desired=np.array([0.0, 1.0]), decimal=15
    )


@pytest.mark.parametrize(
    "tuid, has_cal",
    (
        ("20210322-205253-758-6689ca-T1 at 4.715GHz", False),
        ("20210827-174946-357-70a986-T1 experiment q0", True),
        ("20210422-104958-297-7d6034-Ramsey oscillation at 4.715GHz", False),
        ("20210827-175004-087-ab1aab-Ramsey oscillation q0 at 4.9969 GHz", True),
        ("20210901-132357-561-5c3ef7-Ramsey oscillation q0 at 6.1400 GHz", True),
        ("20210827-175021-521-251f28-Echo experiment q0", True),
        ("20210420-001339-580-97bdef-Echo at 4.715GHz", False),
    ),
)
def test_has_calibration_points_datasets(tmp_test_data_dir, angles, tuid, has_cal):
    set_datadir(tmp_test_data_dir)

    a_obj = SingleQubitTimedomainAnalysis(tuid=tuid).run(calibration_points=False)
    # test many rotations on IQ plane
    data = a_obj.dataset_processed.S21.values
    for angle in angles:
        assert has_calibration_points(data * np.exp(1j * angle)) == has_cal

    # test more cal points per qubit state
    assert (
        has_calibration_points(
            np.concatenate((data, data[-2:])),
            indices_state_0=(-4, -2),
            indices_state_1=(-3, -1),
        )
        == has_cal
    )
