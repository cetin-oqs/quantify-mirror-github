# pylint: disable=missing-module-docstring
# pylint: disable=missing-function-docstring

from copy import deepcopy
import io
import json
import pickle

import numpy as np
import pytest

from quantify.backends.circuit_to_device import (
    DeviceCompilationConfig,
    compile_circuit_to_device_with_config_validation,
)
from quantify.backends.graph_compilation import (
    OperationCompilationConfig,
    SerialCompilationConfig,
)
from quantify.operations.gate_library import Measure, Reset
from quantify.operations.measurement_factories import dispersive_measurement_transmon
from quantify.operations.pulse_library import IdlePulse
from quantify.schedules.schedule import Schedule
from quantify.utilities.fast_compilation import (
    NumericList,
    convert_numeric_lists,
    is_numeric_list,
)
from quantify.yaml_utils import yaml


@pytest.fixture(params=[1, 10, 1000], ids=["short", "medium", "long"])
def numbers(request) -> list[float]:
    return np.linspace(0, 1, request.param).tolist()


def test_is_numeric_list_for_numbers(numbers) -> None:
    assert is_numeric_list(numbers)


@pytest.mark.parametrize(
    "value",
    [
        [],
        [True, False],
        ["a", "b"],
        [0.5, "a"],
        [[0.5], [1.5]],
        (0.5, 1.5),
        np.array([0.5, 1.5]),
        NumericList([0.5, 1.5]),
    ],
)
def test_is_numeric_list_for_non_numbers(value) -> None:
    assert is_numeric_list(value) is False


def test_deepcopy_numeric_list(numbers) -> None:
    numeric_list = NumericList(numbers)

    copied = deepcopy(numeric_list)

    assert copied == numeric_list
    assert copied is not numeric_list
    assert type(copied) is NumericList
    copied.append(2.0)
    assert numeric_list == numbers


def test_deepcopy_numeric_list_referenced_twice(numbers) -> None:
    numeric_list = NumericList(numbers)

    copied = deepcopy({"a": numeric_list, "b": numeric_list})

    assert copied["a"] is copied["b"]
    assert copied["a"] is not numeric_list


class _CountingFloat(float):
    """A number that counts how often ``deepcopy`` visits it."""

    visits = 0

    def __deepcopy__(self, memo):
        _CountingFloat.visits += 1
        return self


def test_deepcopy_numeric_list_does_not_visit_the_items() -> None:
    # This is what makes ``NumericList`` fast: the items are not copied one by one.
    # A plain list would visit every item.
    _CountingFloat.visits = 0
    numeric_list = NumericList(_CountingFloat(i) for i in range(10))

    copied = deepcopy(numeric_list)

    assert copied == numeric_list
    assert _CountingFloat.visits == 0
    deepcopy([_CountingFloat(i) for i in range(10)])
    assert _CountingFloat.visits == 10


def test_numeric_list_behaves_as_list(numbers) -> None:
    numeric_list = NumericList(numbers)

    assert isinstance(numeric_list, list)
    assert numeric_list == numbers
    assert numeric_list + [2.0] == [*numbers, 2.0]
    assert pickle.loads(pickle.dumps(numeric_list)) == numbers


def test_numeric_list_json(numbers) -> None:
    assert json.dumps(NumericList(numbers)) == json.dumps(numbers)


def test_convert_numeric_lists(numbers) -> None:
    value = {
        "weights": list(numbers),
        "nested": {"weights": list(numbers)},
        "list_of_weights": [list(numbers)],
        "names": ["a", "b"],
        "array": np.ones(3),
        "number": 1.0,
    }

    converted = convert_numeric_lists(value)

    assert type(converted["weights"]) is NumericList
    assert type(converted["nested"]["weights"]) is NumericList
    assert type(converted["list_of_weights"][0]) is NumericList
    assert type(converted["names"]) is list
    assert converted["array"] is value["array"]
    assert converted == value
    # The input itself is not modified
    assert type(value["weights"]) is list
    assert type(value["nested"]["weights"]) is list


def test_operation_compilation_config_converts_factory_kwargs(numbers) -> None:
    config = OperationCompilationConfig(
        factory_func=None, factory_kwargs={"weights": numbers, "names": ["a"]}
    )

    assert type(config.factory_kwargs["weights"]) is NumericList
    assert config.factory_kwargs["weights"] == numbers
    assert type(config.factory_kwargs["names"]) is list
    assert type(numbers) is list


def test_operation_compilation_config_converts_on_assignment(numbers) -> None:
    config = OperationCompilationConfig(factory_func=None, factory_kwargs={})

    config.factory_kwargs = {"weights": numbers}

    assert type(config.factory_kwargs["weights"]) is NumericList


def test_yaml_numeric_list(numbers) -> None:
    stream = io.StringIO()

    yaml.dump({"weights": NumericList(numbers)}, stream)
    loaded = yaml.load(stream.getvalue())

    assert list(loaded["weights"]) == numbers


# The tests below compile a schedule from start to finish.

received_weights: list[list[float]] = []


def _idle_with_weights(weights: list[float], duration: float) -> IdlePulse:
    """Stand-in for a factory function: it records the weights it receives."""
    received_weights.append(weights)
    return IdlePulse(duration=duration)


def test_compile_gives_factory_function_a_correct_list(numbers) -> None:
    received_weights.clear()
    device_config = DeviceCompilationConfig(
        clocks={},
        elements={
            "q0": {
                "reset": OperationCompilationConfig(
                    factory_func=_idle_with_weights,
                    factory_kwargs={"weights": numbers, "duration": 1e-6},
                ),
            },
        },
        edges={},
    )
    schedule = Schedule("test")
    schedule.add(Reset("q0"))

    compile_circuit_to_device_with_config_validation(
        schedule,
        config=SerialCompilationConfig(
            name="test", device_compilation_config=device_config
        ),
    )

    assert len(received_weights) == 1
    weights = received_weights[0]
    assert isinstance(weights, list)
    assert weights == numbers
    # List behaviour that an array would not have
    assert weights + [2.0] == [*numbers, 2.0]


def test_compile_measure_with_list_weights_gives_expected_acquisition() -> None:
    n_samples = 50
    sampling_rate = 1e9
    weights_a = np.linspace(0, 1, n_samples).tolist()
    weights_b = np.linspace(1, 0, n_samples).tolist()
    device_config = DeviceCompilationConfig(
        clocks={"q0.ro": 7.04e9},
        elements={
            "q0": {
                "measure": OperationCompilationConfig(
                    factory_func=dispersive_measurement_transmon,
                    gate_info_factory_kwargs=[
                        "acq_channel_override",
                        "coords",
                        "acq_index",
                        "bin_mode",
                        "acq_protocol",
                    ],
                    factory_kwargs={
                        "port": "q0:res",
                        "clock": "q0.ro",
                        "pulse_type": "SquarePulse",
                        "pulse_amp": 0.25,
                        "pulse_duration": 1.6e-07,
                        "acq_delay": 1.2e-07,
                        "acq_duration": n_samples / sampling_rate,
                        "acq_channel": 0,
                        "acq_weights_a": weights_a,
                        "acq_weights_b": weights_b,
                        "acq_weights_sampling_rate": sampling_rate,
                    },
                ),
            },
        },
        edges={},
    )
    schedule = Schedule("test")
    schedule.add(Measure("q0", acq_protocol="NumericalSeparatedWeightedIntegration"))

    compiled_schedule = compile_circuit_to_device_with_config_validation(
        schedule,
        config=SerialCompilationConfig(
            name="test", device_compilation_config=device_config
        ),
    )

    # Measure compiles to one subschedule that holds the pulse and the acquisition
    (subschedule,) = compiled_schedule.operations.values()
    assert isinstance(subschedule, Schedule)
    acquisition_infos = [
        acquisition_info
        for operation in subschedule.operations.values()
        for acquisition_info in operation.data["acquisition_info"]
    ]
    assert len(acquisition_infos) == 1
    waveform_a, waveform_b = acquisition_infos[0]["waveforms"]
    np.testing.assert_array_equal(waveform_a["samples"], weights_a)
    np.testing.assert_array_equal(waveform_b["samples"], weights_b)
    expected_t_samples = np.arange(n_samples) / sampling_rate
    np.testing.assert_allclose(waveform_a["t_samples"], expected_t_samples)
    np.testing.assert_allclose(waveform_b["t_samples"], expected_t_samples)
