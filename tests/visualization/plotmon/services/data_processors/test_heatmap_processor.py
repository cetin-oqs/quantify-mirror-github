import numpy as np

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
