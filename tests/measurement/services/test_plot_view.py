import numpy as np
from qcodes import ManualParameter
import xarray as xr

from quantify.data.handling import initialize_dataset_v2, write_acquisition_v2
from quantify.measurement.services.plot_view import plot_view, unplottable_channels


def _channel(values, name="0", protocol="SSBIntegrationComplex", **attrs):
    dim = f"acq_index_{name}"
    return xr.Dataset(
        {
            name: xr.DataArray(
                np.asarray(values),
                dims=[dim],
                coords={dim: np.arange(len(values))},
                attrs={"acq_protocol": protocol, **attrs},
            )
        }
    )


def _dataset_v2(n_points=5, n_settables=1, n_written=3, **channel_attrs):
    """A dataset v2 of which the first ``n_written`` points hold (1+2j) * point."""
    settables = [
        ManualParameter(f"s{k}", unit="s", label=f"Setting {k}")
        for k in range(n_settables)
    ]
    setpoints = [np.arange(n_points, dtype=float) * (k + 1) for k in range(n_settables)]
    dataset = initialize_dataset_v2(
        settables, setpoints, experiment_attrs={"name": "demo", "grid_2d": False}
    )
    values = (1 + 2j) * np.arange(n_written)
    return write_acquisition_v2(
        dataset,
        [_channel(values, **channel_attrs)],
        first_point=0,
        n_points=n_written,
        batched=True,
    )


def test_plot_view_gives_real_variables_like_a_legacy_dataset():
    dataset = _dataset_v2(units="V", long_name="Signal")

    view = plot_view(dataset)

    assert list(view.data_vars) == ["y0", "y1"]
    np.testing.assert_array_equal(view["y0"].values[:3], [0, 1, 2])
    np.testing.assert_array_equal(view["y1"].values[:3], [0, 2, 4])
    assert view["y0"].attrs["long_name"] == "Signal I"
    assert view["y0"].attrs["units"] == "V"


def test_plot_view_keeps_the_settables_as_the_only_coordinates():
    # Plotmon takes every coordinate for a settable. The name x_extra starts like the
    # name of a settable, but it is not one of x0, x1, ...
    dataset = _dataset_v2(n_settables=2)
    dataset = dataset.assign_coords(
        acq_index_0=("mc_point", np.arange(5)), x_extra=("mc_point", np.arange(5))
    )

    view = plot_view(dataset)

    assert list(view.coords) == ["x0", "x1"]


def test_plot_view_keeps_the_attributes_of_the_dataset():
    dataset = _dataset_v2()

    view = plot_view(dataset)

    assert view.attrs["tuid"] == dataset.attrs["tuid"]
    assert view.attrs["name"] == "demo"
    assert "grid_2d" in view.attrs


def test_plot_view_gives_the_requested_points_only():
    dataset = _dataset_v2(n_points=5, n_written=5)

    view = plot_view(dataset, first_point=2, n_points=2)

    np.testing.assert_array_equal(view["x0"].values, [2.0, 3.0])
    np.testing.assert_array_equal(view["y0"].values, [2, 3])


def test_plot_view_gives_points_that_are_not_written_yet_as_nan():
    dataset = _dataset_v2(n_points=5, n_written=3)

    view = plot_view(dataset, first_point=0, n_points=5)

    np.testing.assert_array_equal(view["x0"].values, [0, 1, 2, 3, 4])
    np.testing.assert_array_equal(view["y0"].values, [0, 1, 2, np.nan, np.nan])


def test_plot_view_leaves_out_a_channel_that_has_other_dimensions():
    dataset = _dataset_v2()
    trace = xr.Dataset(
        {
            "1": xr.DataArray(
                np.ones((5, 4), dtype=complex),
                dims=["mc_point", "trace_index_1"],
                coords={"trace_index_1": np.arange(4)},
                attrs={"acq_protocol": "Trace"},
            )
        }
    )
    dataset = dataset.assign(trace.data_vars).assign_coords(trace.coords)

    view = plot_view(dataset)

    assert list(view.data_vars) == ["y0", "y1"]
    assert list(view.coords) == ["x0"]
    assert unplottable_channels(dataset) == ["1"]


def test_unplottable_channels_is_empty_if_all_channels_can_be_plotted():
    assert unplottable_channels(_dataset_v2()) == []


def test_plot_view_of_a_run_without_channels_has_no_variables():
    # Before the first write there are no channels, only the settables.
    skeleton = initialize_dataset_v2(
        [ManualParameter("s0", unit="s")], [np.arange(5, dtype=float)]
    )

    view = plot_view(skeleton)

    assert not view.data_vars
    assert list(view.coords) == ["x0"]
