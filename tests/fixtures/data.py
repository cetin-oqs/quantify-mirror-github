import pytest

from quantify.data import handling as dh
from quantify.data.experiment import QuantifyExperiment
from quantify.utilities._tests_helpers import (
    get_test_data_dir,
    remove_target_then_copy_from,
    rmdir_recursive,
)


@pytest.fixture(scope="session", autouse=True)
def tmp_test_data_dir(request, tmp_path_factory):
    """
    This is a fixture which uses the pytest tmp_path_factory fixture
    and extends it by copying the entire contents of the test_data
    directory. After the test session is finished, then it calls
    the `cleaup_tmp` method which tears down the fixture and cleans up itself.
    """
    temp_data_dir = tmp_path_factory.mktemp("temp_data")
    remove_target_then_copy_from(source=get_test_data_dir(), target=temp_data_dir)

    def cleanup_tmp():
        rmdir_recursive(root_path=temp_data_dir)

    request.addfinalizer(cleanup_tmp)

    return temp_data_dir


@pytest.fixture
def tmp_experiments_with_metadata(tmp_path):
    dh.set_datadir(tmp_path)
    tuids = [
        "20200430-170837-001-315f36",
        "20200430-170837-002-315f36",
        "20200430-170837-003-315f36",
    ]

    metadata_list = [
        {
            "categories": ["test_1_category", "test_2_category"],
            "title": "Test1 metadata",
            "description": "Test1 metadata description.",
        },
        {
            "categories": ["test_1_category", "test_2_category", "test_3_category"],
            "title": "Test2 metadata",
            "description": "Test2 metadata description.",
        },
        {
            "categories": ["test_1_category", "test_3_category"],
            "title": "Test3 metadata",
            "description": "Test3 metadata description.",
        },
    ]

    for index, tuid in enumerate(tuids):
        _ = dh.create_exp_folder(tuid)
        experiment = QuantifyExperiment(tuid)
        experiment.set_metadata(**metadata_list[index])

    return {tuid: metadata for tuid, metadata in zip(tuids, metadata_list)}
