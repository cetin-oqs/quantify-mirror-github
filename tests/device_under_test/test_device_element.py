import pytest


@pytest.fixture
def transmon_element_with_params(mock_setup_basic_transmon_with_standard_params):
    qubit = mock_setup_basic_transmon_with_standard_params["q0"]
    qubit.measure.acq_delay(123e-9)
    yield qubit
