from __future__ import annotations

import importlib
import logging
from types import SimpleNamespace
from uuid import uuid4

import pytest
from qcodes import Instrument
import xarray as xr

from quantify.backends.graph_compilation import SerialCompilationConfig, SerialCompiler
from quantify.backends.qblox_scheduler.backend import (
    QbloxSchedulerHardwareCompilationConfig,
)
from quantify.instrument_coordinator import InstrumentCoordinator
from quantify.instrument_coordinator.components.qblox_scheduler import (
    QbloxSchedulerInstrumentCoordinatorComponent,
)
from quantify.operations.gate_library import Reset
from quantify.schedules.schedule import Schedule

_CONFIG_TYPE = (
    "quantify.backends.qblox_scheduler.backend.QbloxSchedulerHardwareCompilationConfig"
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


class _RecordingHardwareAgent:
    """Fake HardwareAgent recording run() calls; class attrs reset per test."""

    run_calls: list[dict] = []
    run_side_effect: Exception | None = None

    def __init__(self, **kwargs):
        _ = kwargs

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
    class FakeInstrument:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    class FakeHardwareAgent:
        instances: list[FakeHardwareAgent] = []

        def __init__(self, **kwargs):
            _ = kwargs
            self.measurement_control = FakeInstrument()
            self.instrument_coordinator = FakeInstrument()
            self.quantum_device = FakeInstrument()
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

    with caplog.at_level(
        logging.INFO,
        logger="quantify.instrument_coordinator.components.qblox_scheduler",
    ):
        _run_with_hardware_configuration({"hardware_description": {"version": 2}})
    assert len(FakeHardwareAgent.instances) == 2
    assert "Hardware configuration changed" in caplog.text

    stale_agent, active_agent = FakeHardwareAgent.instances
    assert stale_agent.measurement_control.closed
    assert stale_agent.instrument_coordinator.closed
    assert stale_agent.quantum_device.closed
    assert not active_agent.measurement_control.closed
    assert not active_agent.instrument_coordinator.closed
    assert not active_agent.quantum_device.closed

    component.close()
    assert active_agent.measurement_control.closed
    assert active_agent.instrument_coordinator.closed
    assert active_agent.quantum_device.closed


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

    schedule = Schedule("qblox-scheduler-integration-test")
    schedule.add(Reset("q0"))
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
