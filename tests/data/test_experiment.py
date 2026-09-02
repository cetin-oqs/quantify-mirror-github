# pylint: disable=missing-module-docstring
# pylint: disable=missing-class-docstring
# pylint: disable=missing-function-docstring

from pathlib import Path

import numpy as np
import pytest
from qcodes import ManualParameter
import xarray as xr

from quantify.data import handling as dh
from quantify.data.constants import METADATA_FILENAME
from quantify.data.experiment import QuantifyExperiment
from tests.fixtures.data import *  # noqa: F403

TUID_1D_1PLOT = "20200430-170837-001-315f36"
TUID_TEST_DATASET = "20220929-160100-080-f76ffd"


def mk_dataset_complex_array(complex_float=1.0 + 5.0j, complex_int=1 + 4j):
    dataset = xr.Dataset(
        data_vars={
            "y0": ("dim_0", np.array([complex_int] * 5)),
            "y1": ("dim_0", np.array([complex_float] * 5)),
        },
        coords={"x0": np.linspace(0, 5, 5)},
    )
    return dataset


def test_quantify_experiment(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = TUID_1D_1PLOT
    folder = dh.create_exp_folder(tuid)
    _ = folder  # Unused directory name folder
    experiment = QuantifyExperiment(tuid)

    assert experiment.tuid == tuid

    assert tuid in experiment.__repr__()
    snap = {"snap": 1, "snap2": "str"}
    experiment.save_snapshot(snap)
    assert experiment.load_snapshot() == snap


def test_quantify_experiment_load_and_save_text(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = TUID_1D_1PLOT
    dh.create_exp_folder(tuid)
    experiment = QuantifyExperiment(tuid)

    text = "text to be saved"
    rel_path = "directory/file.txt"

    for compression in ["none", "gzip", "lzma"]:
        experiment.save_text(text, rel_path, compression=compression)
        assert experiment.load_text(rel_path) == text


def test_quantify_experiment_load_and_save_text_default_value(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = TUID_1D_1PLOT
    dh.create_exp_folder(tuid)
    experiment = QuantifyExperiment(tuid)

    text = "text to be saved"
    rel_path = "directory/file.txt"

    experiment.save_text(text, rel_path)
    assert experiment.load_text(rel_path) == text


def test_quantify_experiment_no_name(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = dh.gen_tuid()
    dh.create_exp_folder(tuid)
    experiment = QuantifyExperiment(tuid)

    assert experiment.experiment_name == ""


def test_quantify_experiment_name(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = dh.gen_tuid()
    dh.create_exp_folder(tuid, name="myname")
    experiment = QuantifyExperiment(tuid)

    assert experiment.experiment_name == "myname"


def test_quantify_experiment_load_and_save_metadata(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = TUID_1D_1PLOT
    dh.create_exp_folder(tuid)
    experiment = QuantifyExperiment(tuid)
    with pytest.raises(FileNotFoundError):
        _ = experiment.load_metadata()

    dictionary = {"key": "entry to be saved"}
    experiment.save_metadata(dictionary)
    assert experiment.load_metadata() == dictionary
    for compression in ["none", "gzip"]:
        experiment.save_metadata(dictionary, compression=compression)
        assert experiment.load_metadata() == dictionary


def test_quantify_experiment_save_and_load_dataset(tmp_test_data_dir):
    complex_float = 1.0 + 6.0j
    complex_int = 1 + 3j
    dataset = mk_dataset_complex_array(
        complex_float=complex_float, complex_int=complex_int
    )
    label = "test_dataset"
    dataset.attrs["name"] = label
    tuid = TUID_TEST_DATASET

    dh.set_datadir(tmp_test_data_dir)

    experiment = QuantifyExperiment(tuid)

    experiment.write_dataset(dataset)

    load_dataset = experiment.load_dataset()
    path = dh.locate_experiment_container(tuid)
    load_label = path[-len(label) :]

    assert load_dataset.y0.values[0] == complex_int
    assert load_dataset.y1.values[0] == complex_float
    assert load_dataset.name == label
    assert load_label == label


@pytest.mark.xfail(
    reason="The test is randomly failing due to issues with test suite setup/teardown."
)
def test_quantify_experiment_no_tuid(tmp_test_data_dir):
    dh.set_datadir(tmp_test_data_dir)
    tuid = TUID_1D_1PLOT
    ds = dh.load_dataset(tuid)
    experiment = QuantifyExperiment(tuid=None, dataset=ds)
    assert experiment.tuid == ds.tuid


def test_quantify_experiment_write_dataset_with_no_name_attribute_succeeds(
    tmp_test_data_dir,
):
    dh.set_datadir(tmp_test_data_dir)
    x = ManualParameter("x", unit="m", label="X position")
    z = ManualParameter("z", unit="V", label="Signal amplitude")
    dset = dh.initialize_dataset([x], np.empty((5, 1)), [z])
    e = QuantifyExperiment(tuid=None, dataset=dset)
    e.write_dataset(dset)  # Raises exception in 0.6.5


def test_set_metadata(tmp_path, recwarn):
    dh.set_datadir(tmp_path)
    tuid = TUID_1D_1PLOT
    folder = dh.create_exp_folder(tuid)
    metadata = {
        "categories": ["test_1_category", "test_2_category"],
        "title": "Test metadata",
        "description": "Test metadata description.",
    }

    experiment = QuantifyExperiment(tuid)
    experiment_metadata_path = experiment.set_metadata(**metadata)

    assert experiment_metadata_path == str(Path(folder) / METADATA_FILENAME)
    assert len(recwarn) == 0

    exp_metadata = experiment.load_metadata()
    assert exp_metadata["categories"] == metadata["categories"]
    assert exp_metadata["title"] == metadata["title"]
    assert exp_metadata["description"] == metadata["description"]


def test_set_metadata_default_merges_with_existing(tmp_path, recwarn):
    """override defaults to False, so calling set_metadata again (without
    passing override) must merge with existing metadata, not replace it."""
    dh.set_datadir(tmp_path)
    tuid = TUID_1D_1PLOT
    dh.create_exp_folder(tuid)
    experiment = QuantifyExperiment(tuid)

    experiment.set_metadata(categories=["test_1_category"], title="First title")
    experiment.set_metadata(categories=["test_2_category"])

    assert len(recwarn) == 0

    exp_metadata = experiment.load_metadata()
    assert exp_metadata["categories"] == ["test_1_category", "test_2_category"]
    assert exp_metadata["title"] == "First title"


def test_set_metadata_override_true_warns(tmp_path):
    dh.set_datadir(tmp_path)
    tuid = TUID_1D_1PLOT
    dh.create_exp_folder(tuid)
    experiment = QuantifyExperiment(tuid)

    with pytest.warns(UserWarning, match="override=True"):
        experiment.set_metadata(categories=["test_1_category"], override=True)


def test_set_metadata_with_no_override(tmp_path):
    dh.set_datadir(tmp_path)
    tuid = TUID_1D_1PLOT
    folder = dh.create_exp_folder(tuid)
    metadata = {
        "categories": ["test_1_category", "test_2_category"],
        "title": "Test metadata",
        "description": "Test metadata description.",
    }

    experiment = QuantifyExperiment(tuid)
    experiment_metadata_path = experiment.set_metadata(**metadata)

    metadata_update = {
        "categories": ["test_1_category", "test_2_category", "test_3_category"],
        "title": "Test update metadata",
        "description": "Test update metadata description.",
    }

    experiment_metadata_path = experiment.set_metadata(
        **metadata_update, override=False
    )

    assert experiment_metadata_path == str(Path(folder) / METADATA_FILENAME)

    exp_metadata = experiment.load_metadata()
    assert exp_metadata["categories"] != metadata["categories"]
    assert exp_metadata["categories"] == metadata_update["categories"]
    assert exp_metadata["title"] != metadata["title"]
    assert exp_metadata["title"] == metadata_update["title"]
    assert exp_metadata["description"] != metadata["description"]
    assert exp_metadata["description"] == metadata_update["description"]
