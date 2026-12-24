import numpy as np
from qcodes import ManualParameter
import xarray as xr

from quantify.data.handling import initialize_dataset_v2, write_acquisition_v2
from quantify.measurement.services.experiments import update_experiment_v2


def _dataset_v2(n_settables, n_points=5, n_written=3):
    """A dataset v2 of which the first ``n_written`` points hold (1+2j) * point."""
    settables = [ManualParameter(f"s{k}", unit="s") for k in range(n_settables)]
    setpoints = [np.arange(n_points, dtype=float) * (k + 1) for k in range(n_settables)]
    dataset = initialize_dataset_v2(settables, setpoints)
    values = (1 + 2j) * np.arange(n_written)
    channel = xr.Dataset(
        {
            "0": xr.DataArray(
                values,
                dims=["acq_index_0"],
                coords={"acq_index_0": np.arange(n_written)},
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        }
    )
    return write_acquisition_v2(
        dataset, [channel], first_point=0, n_points=n_written, batched=True
    )


def _messages(dataset, first_point, n_points):
    updates = update_experiment_v2(dataset, "mc", first_point, n_points)
    return {update.plot_name: update.data.model_dump() for update in updates}


def test_the_update_of_a_1d_sweep_has_the_points_of_the_write():
    dataset = _dataset_v2(n_settables=1, n_written=5)

    data = _messages(dataset, first_point=2, n_points=2)

    assert list(data) == ["x0_y0", "x0_y1"]
    assert data["x0_y0"]["sequence_ids"] == [2, 3]
    assert data["x0_y0"]["tuid"] == [dataset.attrs["tuid"]] * 2
    assert data["x0_y0"]["x0"] == [2.0, 3.0]
    assert data["x0_y0"]["y0"] == [2.0, 3.0]
    assert data["x0_y1"]["y1"] == [4.0, 6.0]


def test_a_2d_sweep_gets_a_plot_for_each_settable_and_a_heatmap():
    dataset = _dataset_v2(n_settables=2, n_written=5)

    data = _messages(dataset, first_point=1, n_points=1)

    assert list(data) == [
        "x0_y0",
        "x0_y1",
        "x1_y0",
        "x1_y1",
        "heatmap_y0",
        "heatmap_y1",
    ]
    assert data["x1_y1"]["x1"] == [2.0]
    assert data["x1_y1"]["y1"] == [2.0]


def test_a_sweep_of_three_settables_gets_a_plot_for_each_settable_and_no_heatmap():
    dataset = _dataset_v2(n_settables=3, n_written=5)

    data = _messages(dataset, first_point=1, n_points=1)

    assert list(data) == ["x0_y0", "x0_y1", "x1_y0", "x1_y1", "x2_y0", "x2_y1"]
    assert data["x2_y1"]["x2"] == [3.0]
    assert data["x2_y1"]["y1"] == [2.0]


def test_the_first_update_gives_the_heatmap_all_setpoints():
    # So the image of a grid has its final size from the first update, as with a
    # legacy dataset.
    dataset = _dataset_v2(n_settables=2, n_points=5, n_written=3)

    data = _messages(dataset, first_point=0, n_points=3)

    assert data["x0_y0"]["sequence_ids"] == [0, 1, 2]
    heatmap = data["heatmap_y0"]
    assert heatmap["sequence_ids"] == [0, 1, 2, 3, 4]
    assert heatmap["x0"] == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert heatmap["x1"] == [0.0, 2.0, 4.0, 6.0, 8.0]
    np.testing.assert_array_equal(heatmap["y0"], [0, 1, 2, np.nan, np.nan])


def test_a_later_update_gives_the_heatmap_the_new_points_only():
    dataset = _dataset_v2(n_settables=2, n_points=5, n_written=5)

    data = _messages(dataset, first_point=3, n_points=2)

    heatmap = data["heatmap_y0"]
    assert heatmap["sequence_ids"] == [3, 4]
    assert heatmap["x0"] == [3.0, 4.0]
    assert heatmap["x1"] == [6.0, 8.0]
    assert heatmap["y0"] == [3.0, 4.0]


def test_there_is_nothing_to_update_without_channels():
    skeleton = initialize_dataset_v2(
        [ManualParameter("s0", unit="s")], [np.arange(5, dtype=float)]
    )

    assert not list(update_experiment_v2(skeleton, "mc", 0, 1))
