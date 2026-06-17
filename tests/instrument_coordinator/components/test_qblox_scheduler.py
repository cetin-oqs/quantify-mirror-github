from __future__ import annotations

import importlib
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


def test_start_raises_clear_error_when_qblox_scheduler_is_missing(mocker):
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

    with pytest.raises(ModuleNotFoundError, match="pip install --pre"):
        component.start()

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
    dataset = component.retrieve_acquisition()

    assert isinstance(dataset, xr.Dataset)
    assert FakeHardwareAgent.last_run_kwargs is not None
    assert FakeHardwareAgent.last_run_kwargs["schedule"] == fake_schedule

    component.close()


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

    instrument_coordinator.prepare(compiled_schedule)
    instrument_coordinator.start()
    dataset = instrument_coordinator.retrieve_acquisition()

    assert isinstance(dataset, xr.Dataset)
    assert FakeHardwareAgent.last_run_kwargs is not None
