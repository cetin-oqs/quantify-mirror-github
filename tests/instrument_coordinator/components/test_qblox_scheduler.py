from __future__ import annotations

import importlib
import logging
from types import SimpleNamespace
from typing import TYPE_CHECKING
from uuid import uuid4
import warnings

from pydantic import ValidationError
import pytest
from qcodes import Instrument
from qcodes.instrument import InstrumentBase
import xarray as xr

from quantify.backends.graph_compilation import SerialCompilationConfig, SerialCompiler
from quantify.backends.qblox_scheduler import (
    QbloxSchedulerHardwareCompilationConfig,
)
from quantify.instrument_coordinator import InstrumentCoordinator
from quantify.instrument_coordinator.components.qblox_scheduler import (
    QbloxSchedulerInstrumentCoordinatorComponent,
)
from quantify.operations.pulse_library import SquarePulse
from quantify.schedules.schedule import Schedule

if TYPE_CHECKING:
    from qblox_scheduler.qblox.hardware_agent import HardwareAgent

_CONFIG_TYPE = (
    "quantify.backends.qblox_scheduler.QbloxSchedulerHardwareCompilationConfig"
)


@pytest.fixture
def _require_qblox_scheduler():
    pytest.importorskip("qblox_scheduler.operations.operation")


@pytest.fixture(autouse=True)
def _close_all_instruments():
    Instrument.close_all()
    yield
    Instrument.close_all()


def test_wait_done_raises_clear_error_when_qblox_scheduler_is_missing(mocker):
    component = QbloxSchedulerInstrumentCoordinatorComponent()
    component.prepare(
        {
            "timeable_schedule": None,
            "hardware_configuration": {"hardware_description": {}},
        }
    )

    original_import_module = importlib.import_module

    def _raise_module_not_found(name: str, package: str | None = None):
        if name.startswith("qblox_scheduler"):
            raise ModuleNotFoundError(name)
        return original_import_module(name, package)

    mocker.patch(
        "quantify.instrument_coordinator.components.qblox_scheduler"
        ".importlib.import_module",
        side_effect=_raise_module_not_found,
    )

    component.start()
    with pytest.raises(ModuleNotFoundError, match="pip install --pre"):
        component.wait_done(timeout_sec=10)

    component.close()


def test_component_executes_with_mocked_hardware_agent(mocker):
    class FakeHardwareAgent:
        last_run_kwargs = None

        def __init__(self, **kwargs):
            _ = kwargs

        def run(self, **kwargs):
            type(self).last_run_kwargs = kwargs
            return xr.Dataset(
                data_vars={"acq0": (["acq_index_acq0"], [1.0])},
                coords={"acq_index_acq0": [0]},
            )

    original_import_module = importlib.import_module

    def _fake_import_module(module_name: str, package: str | None = None):
        if module_name == "qblox_scheduler.qblox.hardware_agent":
            return SimpleNamespace(HardwareAgent=FakeHardwareAgent)
        return original_import_module(module_name, package)

    mocker.patch(
        "quantify.instrument_coordinator.components.qblox_scheduler"
        ".importlib.import_module",
        side_effect=_fake_import_module,
    )

    fake_schedule = "fake-timeable-schedule"
    component = QbloxSchedulerInstrumentCoordinatorComponent()
    component.prepare(
        {
            "timeable_schedule": fake_schedule,
            "hardware_configuration": {
                "config_type": "QbloxHardwareCompilationConfig",
            },
        }
    )

    component.start()
    component.wait_done(timeout_sec=123)
    dataset = component.retrieve_acquisition()

    assert isinstance(dataset, xr.Dataset)
    assert FakeHardwareAgent.last_run_kwargs is not None
    assert FakeHardwareAgent.last_run_kwargs["schedule"] == fake_schedule
    assert FakeHardwareAgent.last_run_kwargs["timeout"] == 123

    component.close()


@pytest.mark.parametrize(
    ("component_kwargs", "expected"),
    [
        ({}, True),
        ({"recreate_instruments": True}, True),
        ({"recreate_instruments": False}, False),
    ],
)
def test_recreate_instruments_is_forwarded_to_the_hardware_agent(
    mocker, component_kwargs, expected
):
    created_with = {}

    class FakeHardwareAgent:
        def __init__(self, **kwargs):
            created_with.update(kwargs)

        def run(self, **kwargs):
            _ = kwargs
            return xr.Dataset()

    original_import_module = importlib.import_module

    def _fake_import_module(module_name: str, package: str | None = None):
        if module_name == "qblox_scheduler.qblox.hardware_agent":
            return SimpleNamespace(HardwareAgent=FakeHardwareAgent)
        return original_import_module(module_name, package)

    mocker.patch(
        "quantify.instrument_coordinator.components.qblox_scheduler"
        ".importlib.import_module",
        side_effect=_fake_import_module,
    )

    component = QbloxSchedulerInstrumentCoordinatorComponent(**component_kwargs)
    component.prepare(
        {
            "timeable_schedule": "fake-timeable-schedule",
            "hardware_configuration": {
                "config_type": "QbloxHardwareCompilationConfig",
            },
        }
    )
    component.start()
    component.wait_done(timeout_sec=10)

    assert created_with["recreate_instruments"] is expected

    component.close()


class _RecordingHardwareAgent:
    """Fake HardwareAgent recording run() calls; class attrs reset per test."""

    run_calls: list[dict] = []
    run_side_effect: Exception | None = None

    def __init__(self, **kwargs):
        _ = kwargs
        self.cluster = object()

    def get_clusters(self):
        return {"cluster0": self.cluster}

    def run(self, **kwargs):
        type(self).run_calls.append(kwargs)
        if type(self).run_side_effect is not None:
            raise type(self).run_side_effect
        return xr.Dataset(
            data_vars={"acq0": (["acq_index_acq0"], [1.0])},
            coords={"acq_index_acq0": [0]},
        )


@pytest.fixture
def mock_hardware_agent(mocker):
    _RecordingHardwareAgent.run_calls = []
    _RecordingHardwareAgent.run_side_effect = None
    original_import_module = importlib.import_module

    def _fake_import_module(module_name: str, package: str | None = None):
        if module_name == "qblox_scheduler.qblox.hardware_agent":
            return SimpleNamespace(HardwareAgent=_RecordingHardwareAgent)
        return original_import_module(module_name, package)

    mocker.patch(
        "quantify.instrument_coordinator.components.qblox_scheduler"
        ".importlib.import_module",
        side_effect=_fake_import_module,
    )
    return _RecordingHardwareAgent


@pytest.fixture
def prepared_component():
    component = QbloxSchedulerInstrumentCoordinatorComponent()
    component.prepare(
        {
            "timeable_schedule": "fake-timeable-schedule",
            "hardware_configuration": {
                "config_type": "QbloxHardwareCompilationConfig",
            },
        }
    )
    yield component
    component.close()


def test_start_does_not_execute(mock_hardware_agent, prepared_component):
    prepared_component.start()

    assert mock_hardware_agent.run_calls == []


def test_wait_done_executes_once_with_timeout(mock_hardware_agent, prepared_component):
    """Execution happens exactly once per started program.

    The first ``wait_done`` call runs the pending program and clears the
    pending flag, so the second call does nothing. This mirrors the
    coordinator flow where both ``retrieve_acquisition()`` and an explicit
    ``wait_done()`` may be called without running the schedule twice.
    """
    prepared_component.start()
    prepared_component.wait_done(timeout_sec=400)
    prepared_component.wait_done(timeout_sec=400)

    assert len(mock_hardware_agent.run_calls) == 1
    assert mock_hardware_agent.run_calls[0]["timeout"] == 400


def test_wait_done_without_start_does_nothing(mock_hardware_agent, prepared_component):
    prepared_component.wait_done(timeout_sec=10)

    assert mock_hardware_agent.run_calls == []


def test_stop_discards_pending_program(mock_hardware_agent, prepared_component):
    prepared_component.start()
    prepared_component.stop()
    prepared_component.wait_done(timeout_sec=10)

    assert mock_hardware_agent.run_calls == []


def test_retrieve_acquisition_before_wait_done_raises(
    mock_hardware_agent, prepared_component
):
    prepared_component.start()
    with pytest.raises(RuntimeError, match="wait_done"):
        prepared_component.retrieve_acquisition()


def test_run_failure_propagates_and_clears_pending(
    mock_hardware_agent, prepared_component
):
    mock_hardware_agent.run_side_effect = TimeoutError("sequencer did not stop")

    prepared_component.start()
    with pytest.raises(TimeoutError, match="sequencer did not stop"):
        prepared_component.wait_done(timeout_sec=10)

    assert prepared_component.is_running is False
    mock_hardware_agent.run_side_effect = None
    prepared_component.wait_done(timeout_sec=10)
    assert len(mock_hardware_agent.run_calls) == 1

    prepared_component.start()
    prepared_component.wait_done(timeout_sec=10)
    assert len(mock_hardware_agent.run_calls) == 2


def test_replacing_hardware_agent_closes_stale_instruments(mocker, caplog):
    class FakeInstrument(InstrumentBase):
        def __init__(self, name):
            super().__init__(name)
            self.closed = False

        def close(self):
            self.closed = True

    class FakeQuantumDevice:
        """Mimics qblox-scheduler's ``SchedulerBaseModel``: not a qcodes instrument.

        Its ``close()`` is a no-op that warns, so it must never be called.
        """

        def __init__(self):
            self.closed = False

        def close(self):
            warnings.warn(
                "QuantumDevice is not an instrument, no need to close it!",
                UserWarning,
                stacklevel=2,
            )
            self.closed = True

    class FakeHardwareAgent:
        instances: list[FakeHardwareAgent] = []
        _num_instances_created = 0

        def __init__(self, **kwargs):
            _ = kwargs
            FakeHardwareAgent._num_instances_created += 1
            n = FakeHardwareAgent._num_instances_created
            self.measurement_control = FakeInstrument(f"measurement_control_{n}")
            self.instrument_coordinator = FakeInstrument(f"instrument_coordinator_{n}")
            self.quantum_device = FakeQuantumDevice()
            type(self).instances.append(self)

        def run(self, **kwargs):
            _ = kwargs
            return xr.Dataset()

    original_import_module = importlib.import_module

    def _fake_import_module(module_name: str, package: str | None = None):
        if module_name == "qblox_scheduler.qblox.hardware_agent":
            return SimpleNamespace(HardwareAgent=FakeHardwareAgent)
        return original_import_module(module_name, package)

    mocker.patch(
        "quantify.instrument_coordinator.components.qblox_scheduler"
        ".importlib.import_module",
        side_effect=_fake_import_module,
    )

    component = QbloxSchedulerInstrumentCoordinatorComponent()

    def _run_with_hardware_configuration(hardware_configuration):
        component.prepare(
            {
                "timeable_schedule": "fake-timeable-schedule",
                "hardware_configuration": hardware_configuration,
            }
        )
        component.start()
        component.wait_done(timeout_sec=10)

    _run_with_hardware_configuration({"hardware_description": {"version": 1}})
    _run_with_hardware_configuration({"hardware_description": {"version": 1}})
    assert len(FakeHardwareAgent.instances) == 1

    with (
        caplog.at_level(
            logging.DEBUG,
            logger="quantify.instrument_coordinator.components.qblox_scheduler",
        ),
        warnings.catch_warnings(),
    ):
        warnings.simplefilter("error")
        _run_with_hardware_configuration({"hardware_description": {"version": 2}})
    assert len(FakeHardwareAgent.instances) == 2
    assert "Hardware description changed" in caplog.text
    assert "Skipping close of quantum_device" in caplog.text

    stale_agent, active_agent = FakeHardwareAgent.instances
    assert stale_agent.measurement_control.closed
    assert stale_agent.instrument_coordinator.closed
    assert not stale_agent.quantum_device.closed
    assert not active_agent.measurement_control.closed
    assert not active_agent.instrument_coordinator.closed
    assert not active_agent.quantum_device.closed
    assert "Failed to close" not in caplog.text

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        component.close()
    assert active_agent.measurement_control.closed
    assert active_agent.instrument_coordinator.closed
    assert not active_agent.quantum_device.closed
    assert "Failed to close" not in caplog.text


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_compile_and_execute_via_instrument_coordinator(mocker):
    class FakeHardwareAgent:
        last_run_kwargs = None

        def __init__(self, **kwargs):
            _ = kwargs

        def run(self, **kwargs):
            type(self).last_run_kwargs = kwargs
            return xr.Dataset(
                data_vars={"acq0": (["acq_index_acq0"], [1.0])},
                coords={"acq_index_acq0": [0]},
            )

    original_import_module = importlib.import_module

    def _fake_import_module(module_name: str, package: str | None = None):
        if module_name == "qblox_scheduler.qblox.hardware_agent":
            return SimpleNamespace(HardwareAgent=FakeHardwareAgent)
        return original_import_module(module_name, package)

    mocker.patch(
        "quantify.instrument_coordinator.components.qblox_scheduler"
        ".importlib.import_module",
        side_effect=_fake_import_module,
    )

    # Pulse level: this configuration has no device compilation config, so a gate
    # would never be expanded into pulses and could not be executed.
    schedule = Schedule("qblox-scheduler-integration-test")
    schedule.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))
    backend_hardware_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
        {
            "config_type": _CONFIG_TYPE,
            "hardware_description": {},
            "hardware_options": {},
            "connectivity": {"graph": []},
        }
    )
    compilation_config = SerialCompilationConfig(
        name="qblox-scheduler-integration-config",
        hardware_compilation_config=backend_hardware_cfg,
    )
    compiler = SerialCompiler(name=f"qblox_scheduler_{uuid4().hex[:8]}")
    compiled_schedule = compiler.compile(schedule=schedule, config=compilation_config)

    instrument_coordinator = InstrumentCoordinator(
        name=f"ic_{uuid4().hex[:8]}",
        add_default_generic_icc=False,
    )
    component = QbloxSchedulerInstrumentCoordinatorComponent()
    instrument_coordinator.add_component(component)
    instrument_coordinator.timeout(400)

    instrument_coordinator.prepare(compiled_schedule)
    instrument_coordinator.start()
    dataset = instrument_coordinator.retrieve_acquisition()

    assert isinstance(dataset, xr.Dataset)
    assert FakeHardwareAgent.last_run_kwargs is not None
    assert FakeHardwareAgent.last_run_kwargs["timeout"] == 400


def _hardware_configuration(
    *,
    interm_freq: float = 50e6,
    channel: str = "complex_output_0",
    module_type: str = "QCM_RF",
) -> dict:
    """Build a valid Qblox hardware configuration for the fake agent."""
    return {
        "config_type": "QbloxHardwareCompilationConfig",
        "hardware_description": {
            "cluster0": {
                "instrument_type": "Cluster",
                "ref": "internal",
                "modules": {"1": {"instrument_type": module_type}},
            }
        },
        "hardware_options": {
            "modulation_frequencies": {"q0:mw-q0.01": {"interm_freq": interm_freq}}
        },
        "connectivity": {"graph": [[f"cluster0.module1.{channel}", "q0:mw"]]},
    }


class _ConfigHoldingHardwareAgent:
    """Fake HardwareAgent that validates its configuration like the real one.

    ``hardware_configuration`` raises ``TypeError`` until ``run()`` has
    validated the raw dictionary, mirroring ``HardwareAgent`` before
    ``connect_clusters()`` has been called.
    """

    instances: list[_ConfigHoldingHardwareAgent] = []
    run_side_effect: Exception | None = None

    def __init__(self, hardware_configuration, **kwargs):
        _ = kwargs
        self.raw_configuration = hardware_configuration
        self.validated_configuration = None
        type(self).instances.append(self)

    @property
    def hardware_configuration(self):
        if self.validated_configuration is None:
            raise TypeError(
                "Hardware not initialized yet, please do so with `connect_clusters`"
            )
        return self.validated_configuration

    def run(self, **kwargs):
        _ = kwargs
        if type(self).run_side_effect is not None:
            raise type(self).run_side_effect
        from qblox_scheduler.backends.qblox_backend import (
            QbloxHardwareCompilationConfig,
        )

        self.validated_configuration = QbloxHardwareCompilationConfig.model_validate(
            self.validated_configuration or self.raw_configuration
        )
        return xr.Dataset()


@pytest.fixture
def config_holding_agent(mocker):
    _ConfigHoldingHardwareAgent.instances = []
    _ConfigHoldingHardwareAgent.run_side_effect = None
    original_import_module = importlib.import_module

    def _fake_import_module(module_name: str, package: str | None = None):
        if module_name == "qblox_scheduler.qblox.hardware_agent":
            return SimpleNamespace(HardwareAgent=_ConfigHoldingHardwareAgent)
        return original_import_module(module_name, package)

    mocker.patch(
        "quantify.instrument_coordinator.components.qblox_scheduler"
        ".importlib.import_module",
        side_effect=_fake_import_module,
    )
    return _ConfigHoldingHardwareAgent


@pytest.fixture
def component():
    component = QbloxSchedulerInstrumentCoordinatorComponent()
    yield component
    component.close()


def _run_configuration(component, hardware_configuration: dict) -> None:
    component.prepare(
        {
            "timeable_schedule": "fake-timeable-schedule",
            "hardware_configuration": hardware_configuration,
        }
    )
    component.start()
    component.wait_done(timeout_sec=10)


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_hardware_agent_is_reused_when_configuration_is_unchanged(
    component,
    config_holding_agent,
    caplog,
):
    with caplog.at_level(
        logging.DEBUG,
        logger="quantify.instrument_coordinator.components.qblox_scheduler",
    ):
        _run_configuration(component, _hardware_configuration())
        _run_configuration(component, _hardware_configuration())

    assert len(config_holding_agent.instances) == 1
    assert "Updated the hardware configuration" not in caplog.text


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_hardware_agent_is_reused_when_hardware_options_change(
    component, config_holding_agent
):
    """A tuning value write must not replace the agent or its cluster."""
    _run_configuration(component, _hardware_configuration(interm_freq=50e6))
    agent = config_holding_agent.instances[0]
    modulation_frequencies = (
        agent.hardware_configuration.hardware_options.modulation_frequencies
    )
    assert modulation_frequencies["q0:mw-q0.01"].interm_freq == 50e6

    _run_configuration(component, _hardware_configuration(interm_freq=99e6))

    assert len(config_holding_agent.instances) == 1
    agent = config_holding_agent.instances[0]
    modulation_frequencies = (
        agent.hardware_configuration.hardware_options.modulation_frequencies
    )
    assert modulation_frequencies["q0:mw-q0.01"].interm_freq == 99e6


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_cluster_survives_a_hardware_options_change(component):
    """The qcodes Cluster object must not be closed by a tuning value write."""

    def _agent_for(interm_freq: float) -> HardwareAgent:
        component.prepare(
            {
                "timeable_schedule": "fake-timeable-schedule",
                "hardware_configuration": _hardware_configuration(
                    interm_freq=interm_freq
                ),
            }
        )
        agent = component._get_or_create_hardware_agent(component._program)
        agent.connect_clusters()
        return agent

    with pytest.warns(UserWarning, match="dummy cluster"):
        first_agent = _agent_for(50e6)
    cluster_before = first_agent.get_clusters()["cluster0"]

    second_agent = _agent_for(99e6)
    cluster_after = second_agent.get_clusters()["cluster0"]

    assert second_agent is first_agent
    assert cluster_after is cluster_before
    compilation_config = (
        second_agent.quantum_device.generate_compilation_config()
    ).hardware_compilation_config
    assert (
        compilation_config.hardware_options.modulation_frequencies[
            "q0:mw-q0.01"
        ].interm_freq
        == 99e6
    )


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_hardware_agent_is_reused_when_connectivity_changes(
    component, config_holding_agent
):
    _run_configuration(component, _hardware_configuration(channel="complex_output_0"))
    _run_configuration(component, _hardware_configuration(channel="complex_output_1"))

    assert len(config_holding_agent.instances) == 1
    agent = config_holding_agent.instances[0]
    assert list(agent.hardware_configuration.connectivity.graph.edges) == [
        ("cluster0.module1.complex_output_1", "q0:mw")
    ]


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_hardware_agent_is_replaced_when_hardware_description_changes(
    component, config_holding_agent, caplog
):
    _run_configuration(component, _hardware_configuration(module_type="QCM_RF"))
    with caplog.at_level(
        logging.INFO,
        logger="quantify.instrument_coordinator.components.qblox_scheduler",
    ):
        _run_configuration(
            component,
            _hardware_configuration(module_type="QRM_RF"),
        )

    assert len(config_holding_agent.instances) == 2
    assert "Hardware description changed" in caplog.text


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_hardware_agent_is_replaced_when_the_update_is_rejected(
    component, config_holding_agent, caplog
):
    """A rejected update must not leave a broken configuration behind.

    pydantic does not roll back a failed assignment, so the agent that saw it
    is discarded and a later valid configuration must still run.
    """
    _run_configuration(component, _hardware_configuration())

    with (
        caplog.at_level(
            logging.WARNING,
            logger="quantify.instrument_coordinator.components.qblox_scheduler",
        ),
        pytest.raises(ValidationError),
    ):
        _run_configuration(component, _hardware_configuration(channel="real_output_0"))

    assert "Could not apply the new hardware configuration" in caplog.text
    assert len(config_holding_agent.instances) == 2

    _run_configuration(component, _hardware_configuration(interm_freq=77e6))

    agent = config_holding_agent.instances[-1]
    modulation_frequencies = (
        agent.hardware_configuration.hardware_options.modulation_frequencies
    )
    assert modulation_frequencies["q0:mw-q0.01"].interm_freq == 77e6


@pytest.mark.usefixtures("_require_qblox_scheduler")
def test_hardware_agent_is_replaced_when_it_never_connected(
    component, config_holding_agent
):
    """An agent whose configuration was never validated is replaced, not updated."""
    config_holding_agent.run_side_effect = TimeoutError("sequencer did not stop")
    with pytest.raises(TimeoutError):
        _run_configuration(component, _hardware_configuration())
    assert len(config_holding_agent.instances) == 1

    config_holding_agent.run_side_effect = None
    _run_configuration(component, _hardware_configuration(interm_freq=88e6))

    assert len(config_holding_agent.instances) == 2


def test_hardware_agent_is_none_before_execution(prepared_component):
    """The agent is built from the compiled program, so it exists only after a run."""
    assert prepared_component.hardware_agent is None


def test_hardware_agent_is_available_after_execution(
    mock_hardware_agent, prepared_component
):
    prepared_component.start()
    prepared_component.wait_done(timeout_sec=10)

    assert isinstance(prepared_component.hardware_agent, mock_hardware_agent)


def test_clusters_before_execution_raises(prepared_component):
    with pytest.raises(RuntimeError, match="hardware agent is created when"):
        _ = prepared_component.clusters


def test_clusters_returns_the_clusters_of_the_hardware_agent(
    mock_hardware_agent, prepared_component
):
    prepared_component.start()
    prepared_component.wait_done(timeout_sec=10)

    agent = prepared_component.hardware_agent
    assert prepared_component.clusters == {"cluster0": agent.cluster}
