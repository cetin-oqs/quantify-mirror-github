import numpy as np
import pytest

from quantify.visualization.plotmon.services.data_processors.heatmap_processor import (
    process_heatmap_data,
)
from quantify.visualization.plotmon.utils.figures import HeatmapConfig


def test_process_heatmap_data_basic():
    # Basic test with a simple 2D array
    data = {
        "image": [1, 2, 3, 4],
        "x": [0, 1, 0, 1],
        "y": [10, 10, 20, 20],
    }
    config = HeatmapConfig(grid_2d_uniformly_spaced=True)
    result = process_heatmap_data(data, config)
    assert isinstance(result, dict)
    assert "image" in result
    assert "x" in result
    assert "y" in result
    assert "dw" in result
    assert "dh" in result
    assert "tuid" in result
    # Check output image shape
    assert result["image"][0].shape == (2, 2)


def test_process_heatmap_data_nan_inf():
    # Test with NaN and Inf values
    data = {
        "image": [np.nan, np.inf, 0, -np.inf],
        "x": [0, 1, 0, 1],
        "y": [0, 0, 1, 1],
    }
    config = HeatmapConfig(grid_2d_uniformly_spaced=True)
    result = process_heatmap_data(data, config)
    arr = result["image"][0]
    assert np.isnan(arr[0, 0])
    assert np.isinf(arr[0, 1])
    assert np.isinf(arr[1, 1])


def test_process_heatmap_data_empty():
    # Test with empty arrays
    data = {"image": [], "x": [], "y": []}
    config = HeatmapConfig()
    result = process_heatmap_data(data, config)
    arr = result["image"][0]
    assert arr.shape == (1, 1)
    assert np.isnan(arr[0, 0])


def test_process_heatmap_data_types():
    # Test with different dtypes
    data = {
        "image": [1.0, 2.0, 3.0, 4.0],
        "x": [0, 1, 0, 1],
        "y": [10, 10, 20, 20],
    }
    config = HeatmapConfig(grid_2d_uniformly_spaced=True)
    result = process_heatmap_data(data, config)
    arr = result["image"][0]
    assert arr.dtype == float


def test_process_uniform_settables_heatmap_string_bug():
    # Regression test for bug: np.min fails on string arrays in _build_result
    # This should not raise an exception
    data = {
        "image": [0, 1, 2, 3],
        "x": ["0", "1", "0", "1"],
        "y": ["0", "0", "1", "1"],
    }
    config = HeatmapConfig(one_d_2_settables_uniformly_spaced=True)
    result = process_heatmap_data(data, config)

    # The result should be a dict with an image key
    assert isinstance(result, dict)
    assert "image" in result
    assert result["image"][0].shape == (4, 4)


def test_process_heatmap_data_duplicate_coords_does_not_crash():

    data = {
        "image": [1, 2, 3, 4, 5, 6],
        "x": [0, 0, 1, 1, 1, 1],  # np.unique(x) == 2
        "y": [0, 1, 0, 1, 0, 1],  # np.unique(y) == 2 -> 2*2 = 4 < 6
    }
    # Declared sweep dimensions from the dataset (3 x-points, 2 y-points).
    config = HeatmapConfig(grid_2d_uniformly_spaced=True, xlen=3, ylen=2)
    result = process_heatmap_data(data, config)  # must not raise
    image = result["image"][0]
    assert image.shape == (2, 3)  # (ylen, xlen) after transpose
    # All six acquired z-values are preserved, none dropped.
    assert np.count_nonzero(~np.isnan(image)) == 6


def test_process_heatmap_data_degenerate_axis_does_not_crash():
    data = {
        "image": [1, 2, 3, 4],
        "x": [0, 1, 2, 3],
        "y": [7, 7, 7, 7],  # np.unique(y) == 1
    }
    config = HeatmapConfig(grid_2d_uniformly_spaced=True)  # no declared dims
    result = process_heatmap_data(data, config)  # must not raise
    assert result["image"][0].ndim == 2


@pytest.mark.parametrize("uniform_settables", [False, True])
def test_process_heatmap_data_ignores_unacquired_rows(uniform_settables):
    # run_adaptive pre-fills unacquired rows with zero setpoints and grows the
    # dataset with NaN setpoints; both have NaN values and must not shift the plot.
    rng = np.random.default_rng(0)
    xa, ya = rng.uniform(1, 2, 20), rng.uniform(2, 3, 20)
    pad_zero, pad_nan = np.zeros(12), np.full(12, np.nan)
    x = np.concatenate([xa, pad_zero, pad_nan])
    y = np.concatenate([ya, pad_zero, pad_nan])
    z = np.concatenate([xa + ya, pad_nan, pad_nan])
    data = {"image": z, "x": x, "y": y}
    config = HeatmapConfig(one_d_2_settables_uniformly_spaced=uniform_settables)
    result = process_heatmap_data(data, config)
    placement = [result[k][0] for k in ("x", "y", "dw", "dh")]
    expected = [xa.min(), ya.min(), np.ptp(xa), np.ptp(ya)]
    np.testing.assert_allclose(placement, expected)
    assert np.isfinite(result["image"][0]).any()
