"""Some useful fixtures for testing data handling code."""

from pathlib import Path

import numpy as np
import pytest
from xarray import Dataset

from quantify.analysis import base_analysis as ba
from quantify.data.handling import create_exp_folder, gen_tuid, get_datadir, set_datadir
from quantify.data.types import TUID
from quantify.utilities._tests_helpers import rmdir_recursive  # pyright: ignore


@pytest.fixture(scope="function")
def quantify_data_dir(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    use_tmp_data_dir: bool = True,
) -> str:
    """Fixture that creates a temporary quantify data directory and some test data."""

    prev_datadir = get_datadir()

    if use_tmp_data_dir:
        temp_data_dir = str(tmp_path_factory.mktemp("quantify_data"))

        def cleanup_tmp() -> None:
            rmdir_recursive(root_path=temp_data_dir)
            set_datadir(prev_datadir)  # Restore previous datadir

        request.addfinalizer(cleanup_tmp)
    else:
        temp_data_dir = str(Path.home() / "juice_ext_test_quantify_data")
    set_datadir(temp_data_dir)

    return temp_data_dir


@pytest.fixture(scope="function")
def tuid() -> TUID:
    """Fixture that generates a new TUID."""
    return gen_tuid()


@pytest.fixture(scope="function")
def mock_dataset(tuid: TUID) -> Dataset:
    """Create a mock dataset with a given TUID."""
    return Dataset(
        data_vars={
            "y0": ("dim_0", np.random.random(10)),
            "y1": ("dim_0", np.random.random(10)),
        },
        coords={"x0": ("dim_0", np.arange(10))},
        attrs={"tuid": tuid, "name": "mock_dataset"},
    )


@pytest.fixture(scope="function", autouse=True)
def mock_exp_container(
    quantify_data_dir: str,
    tuid: TUID,
    mock_dataset: Dataset,
) -> str:
    """Fixture that creates a mock experiment container in the quantify data dir."""
    exp_container_dir = create_exp_folder(
        tuid=tuid, name="test_experiment", datadir=quantify_data_dir
    )
    ba.settings["mpl_fig_formats"] = [
        "png",
        "svg",
    ]
    # Run a BasicAnalysis on the dataset write it to disk and create some figures
    analysis = ba.BasicAnalysis(dataset=mock_dataset, plot_figures=True)
    analysis.run()
    ba.settings["mpl_fig_formats"] = []

    return exp_container_dir
